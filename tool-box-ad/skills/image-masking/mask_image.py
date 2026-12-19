"""Review masking coordinates, then export the matching masked PNG."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("policy_id", help="option ID from the authenticated policy catalog")
    parser.add_argument("output", type=Path)
    parser.add_argument("--reviewed", metavar="REVIEW_ID", help="confirm the reviewed result")
    args = parser.parse_args()
    url = os.environ.get("TOOLBOX_IMAGE_MASKING_URL", "")
    token = os.environ.get("TOOLBOX_API_TOKEN")
    endpoint = urlsplit(url)
    local = endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    if not token or not (endpoint.scheme == "https" or local) or endpoint.username or endpoint.password:
        parser.error("configure a trusted HTTPS or loopback API URL and token")
    if args.input.stat().st_size > 12 * 1024 * 1024:
        parser.error("image too large")
    if args.input.resolve() == args.output.resolve():
        parser.error("use a separate output path")
    raw = args.input.read_bytes()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(args.input.suffix.lower())
    if not mime:
        parser.error("unsupported image type")
    with httpx.Client(timeout=180, follow_redirects=False, trust_env=False) as client:
        response = client.post(url, headers={"Authorization": f"Bearer {token}"},
            files={"file": ("upload", raw, mime)}, data={"policy_id": args.policy_id})
        if not response.is_success:
            parser.error(f"masking request failed (HTTP {response.status_code})")
        data = response.json()["data"]
    if data["requires_review"] is not True or data["image"]["sha256"] != hashlib.sha256(raw).hexdigest():
        parser.error("inconsistent review result")
    if data["image"]["coordinate_system"] != "pixel_xyxy_exclusive":
        parser.error("unsupported coordinate system")
    png = base64.b64decode(data["masked_image_base64"], validate=True)
    if not png.startswith(bytes.fromhex("89504e470d0a1a0a")):
        parser.error("invalid masked PNG")
    summary = {key: data[key] for key in ("status", "warnings", "image", "regions")}
    identity = [summary, args.policy_id, hashlib.sha256(png).hexdigest()]
    review_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    if not args.reviewed:
        print(json.dumps({"review_id": review_id, **summary}))
        return
    if args.reviewed != review_id:
        parser.error("result changed; review the current result")
    if data["status"] not in ("completed", "partial") or set(data["warnings"]) - {"semantic_detection_disabled"}:
        parser.error("incomplete detection; use the visual editor")
    with args.output.open("xb") as output:
        output.write(png)


if __name__ == "__main__":
    main()
