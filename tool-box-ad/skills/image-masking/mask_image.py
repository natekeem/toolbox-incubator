"""Plan, review, export and verify masked files through the authenticated ToolBox API."""
import argparse
import hashlib
import io
import json
import os
import sys
from pathlib import Path
import time
from urllib.parse import urlsplit

import httpx
from PIL import Image

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified_png(png, regions=(), size=None):
    with Image.open(io.BytesIO(png)) as image:
        if (image.format != "PNG" or image.mode != "RGB" or image.n_frames != 1
                or image.getexif() or image.text or image.info or (size and image.size != size)):
            raise ValueError("output PNG failed metadata or dimension validation")
        image.load()
        for region in regions:
            if image.crop(region["bbox"]).getextrema() != ((0, 0), (0, 0), (0, 0)):
                raise ValueError("a mask contains unredacted pixels")


def published(path, data, replace=False):
    temp = path.with_name(f".{path.name}.{os.urandom(8).hex()}.tmp")
    try:
        with temp.open("xb") as output:
            output.write(data)
        if replace:
            os.replace(temp, path)
        elif os.name == "nt":
            os.rename(temp, path)
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def operate(client, url, source, args, policy_version, max_bytes):
    with source.open("rb") as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("image too large")
    fields = {"policy_id": [args.policy_id, *args.policy]}
    if policy_version:
        fields["policy_version"] = policy_version
    if args.mode != "legacy" or args.codes:
        fields["settings"] = json.dumps({"mode": args.mode, "codes": args.codes})
    url = url.removesuffix("/mask") + "/detect"
    mime = MIME.get(source.suffix.lower())
    if mime is None:
        raise ValueError("unsupported file extension")
    for attempt in range(2):
        response = client.post(url, files={"file": ("upload", raw, mime)}, data=fields)
        delay = response.headers.get("Retry-After", "")
        if attempt or response.status_code not in (409, 429, 503) or not delay.isascii() or not delay.isdigit():
            break
        if not 0 < int(delay) <= 10:
            break
        time.sleep(int(delay))
    if not response.is_success:
        raise ValueError(f"masking request failed (HTTP {response.status_code})")
    data = response.json()["data"]
    image = data["image"]
    if (data["requires_review"] is not True or image["sha256"] != digest(raw)
            or image["coordinate_system"] != "pixel_xyxy_exclusive"):
        raise ValueError("inconsistent review result")
    summary = {key: data[key] for key in ("status", "warnings", "image", "regions", "policy_version")}
    if args.detect_only:
        return summary, None
    if data["status"] != "completed":
        raise ValueError("partial detection cannot be exported by the agent")
    summary["review_id"] = digest(json.dumps([summary, fields["policy_id"]], sort_keys=True).encode())
    return summary, (raw, mime, data["review_receipt"])


def export_reviewed(client, url, source, summary):
    raw, mime, receipt = source
    plan = {"checked": True, "agent": True, "receipts": [receipt],
            "regions": [{"bbox": region["bbox"]} for region in summary["regions"]]}
    result = client.post(url.removesuffix("/mask") + "/export",
                         files={"file": ("upload", raw, mime)}, data={"review": json.dumps(plan)})
    if not result.is_success:
        raise ValueError(f"reviewed export failed (HTTP {result.status_code})")
    png = result.content
    image = summary["image"]
    verified_png(png, summary["regions"], (image["width"], image["height"]))
    summary["output_sha256"] = digest(png)
    return png


def sources(path, recursive):
    if path.is_file():
        return [path]
    files = path.rglob("*") if recursive else path.iterdir()
    return sorted(file for file in files if file.is_file() and not file.is_symlink()
                  and file.suffix.lower() in MIME)


def verify_manifest(manifest, output):
    directory = output.parent if output.is_file() else output
    for item in manifest["files"]:
        if item.get("action") != "exported":
            continue
        name = item["output"]
        if (Path(name).name != name or not name.lower().endswith(".png")
                or (output.is_file() and name != output.name)):
            raise ValueError("unsafe output path")
        path = directory / name
        if path.is_symlink():
            raise ValueError("symbolic output path")
        raw = path.read_bytes()
        if digest(raw) != item["output_sha256"]:
            raise ValueError(f"output digest mismatch for {name}")
        image = item["image"]
        verified_png(raw, item["regions"], (image["width"], image["height"]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, help="image file or directory")
    parser.add_argument("policy_id", help="shared policy catalog ID")
    parser.add_argument("output", type=Path, help="PNG path for one input or output directory")
    parser.add_argument("--input-file", action="append", type=Path, default=[], help="add another input file")
    parser.add_argument("--policy", action="append", default=[], help="add another shared policy")
    parser.add_argument("--policy-version", help="pin the effective policy digest")
    parser.add_argument("--bundle", type=Path, help="use an approved bundle to pin the authenticated server policy")
    parser.add_argument("--mode", choices=["legacy", "fast", "balanced", "semantic"], default="legacy")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--codes", action="store_true", help="include QR and barcode geometry")
    parser.add_argument("--checkpoint", type=Path, help="save progress atomically after each input")
    parser.add_argument("--resume", action="store_true", help="continue with the existing checkpoint")
    parser.add_argument("--plan", action="store_true", help="enumerate inputs without sending them")
    parser.add_argument("--detect-only", action="store_true", help="return coordinates without requesting a PNG")
    parser.add_argument("--reviewed", metavar="REVIEW_ID", help="confirm a reviewed single-file result")
    parser.add_argument("--reviews", type=Path, help="review manifest approved for a batch export")
    parser.add_argument("--retry", type=Path, help="previous manifest for retrying failed entries")
    parser.add_argument("--manifest", type=Path, help="write results and output digests")
    parser.add_argument("--verify", type=Path, help="verify an existing export manifest against the output directory")
    args = parser.parse_args()

    if args.verify:
        try:
            verify_manifest(json.loads(args.verify.read_text(encoding="utf-8")), args.output)
        except (OSError, ValueError, KeyError) as error:
            parser.error(str(error))
        print("Verified masked PNGs")
        return

    try:
        files = sources(args.input, args.recursive) + args.input_file
    except OSError as error:
        parser.error(str(error))
    if not files:
        parser.error("no supported images")
    batch = args.input.is_dir() or bool(args.input_file)
    if args.input.is_dir() and (args.output.resolve() == args.input.resolve() or args.input.resolve() in args.output.resolve().parents):
        parser.error("choose an output directory outside the input tree")
    if not batch and (args.input.resolve() == args.output.resolve() or args.output.suffix.lower() != ".png"):
        parser.error("use a separate PNG output path")
    if args.plan:
        print(json.dumps({"planned_files": len(files), "policies": [args.policy_id, *args.policy]}))
        return

    if os.getenv("MASKING_AGENT_REQUIRE_APPROVED_BUNDLE") == "1" and not args.bundle:
        parser.error("this Agent requires an approved policy bundle")
    url = os.environ.get("TOOLBOX_IMAGE_MASKING_URL", "").rstrip("/")
    token = os.environ.get("TOOLBOX_API_TOKEN")
    endpoint = urlsplit(url)
    local = endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    if (not token or not (endpoint.scheme == "https" or local) or endpoint.username or endpoint.password
            or endpoint.query or endpoint.fragment or not url.endswith("/mask")):
        parser.error("configure a trusted HTTPS or loopback masking endpoint and token")
    options = [args.policy_id, *args.policy]
    stage = "detect" if args.detect_only else "export" if args.reviews or args.reviewed else "review"
    manifest = {"policies": options, "files": [], "input_count": len(files)}
    checkpoint_key = {"stage": stage, "mode": args.mode, "codes": args.codes}
    completed = []
    bundle_subject = None
    try:
        if args.bundle:
            sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
            from services.masking_core.bundle_keys import verify_approved_bundle

            bundle = json.loads(args.bundle.read_text(encoding="utf-8"))
            bundle_subject = verify_approved_bundle(bundle)
            shared_wire = {k: v for k, v in bundle["policy_v2"].items() if k not in {"scope", "enable_ner"}}
            bundle_version = digest(json.dumps(shared_wire, sort_keys=True).encode())
            if args.policy_version and args.policy_version != bundle_version:
                raise ValueError("requested policy version differs from the approved bundle")
            args.policy_version = bundle_version
        if args.resume and (not args.checkpoint or args.retry):
            raise ValueError("--resume requires --checkpoint and uses the checkpoint instead of --retry")
        if args.checkpoint and args.manifest and args.checkpoint.resolve() == args.manifest.resolve():
            raise ValueError("checkpoint and final manifest paths must differ")
        previous = json.loads((args.checkpoint if args.resume else args.retry).read_text(encoding="utf-8")) if args.resume or args.retry else None
        reviews = json.loads(args.reviews.read_text(encoding="utf-8")) if args.reviews else None
        for saved in (previous, reviews):
            if saved and (saved["policies"] != options or saved["input_count"] != len(files)):
                raise ValueError("manifest inputs or policies changed")
            if saved and args.policy_version and saved.get("policy_version") not in (None, args.policy_version):
                raise ValueError("requested policy version differs from the previous manifest")
        expected = {item["index"]: item for item in reviews["files"]} if reviews else {}
        retry_indices = {item["index"] for item in previous["files"] if item["action"] == "failed"} if previous else None
        if previous:
            completed = [item for item in previous["files"] if item["action"] != "failed"]
            for item in completed:
                index = item["index"]
                if not 1 <= index <= len(files):
                    raise ValueError("invalid input index in previous manifest")
                with files[index-1].open("rb") as source:
                    if hashlib.file_digest(source, "sha256").hexdigest() != item["image"]["sha256"]:
                        raise ValueError("a completed input changed or moved")
            if args.resume:
                if previous.get("checkpoint") != checkpoint_key:
                    raise ValueError("checkpoint mode or processing stage changed")
                verify_manifest(previous, args.output)
                retry_indices = set(range(1, len(files)+1)) - {item["index"] for item in completed}
            manifest["files"].extend(completed)
        if args.checkpoint:
            manifest["checkpoint"] = checkpoint_key
            if not args.resume:
                published(args.checkpoint, json.dumps(manifest, indent=2).encode())
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))

    version = args.policy_version or (previous or reviews or {}).get("policy_version")
    with httpx.Client(timeout=180, follow_redirects=False, trust_env=False,
                      headers={"Authorization": f"Bearer {token}"}) as client:
        if bundle_subject:
            auth = client.get(url.removesuffix("/api/image-masking/mask") + "/api/auth/me")
            if not auth.is_success or (auth.json().get("user") or {}).get("id") != bundle_subject:
                parser.error("authenticated ToolBox user differs from the approved bundle")
        max_bytes = int(os.environ.get("MASKING_MAX_BYTES", str(20 * 1024 * 1024)))
        for index, source in enumerate(files, 1):
            if retry_indices is not None and index not in retry_indices:
                continue
            entry = {"index": index}
            confirmed = args.reviewed if not batch else expected.get(index, {}).get("review_id")
            try:
                summary, reviewed_source = operate(client, url, source, args, version, max_bytes)
                version = summary["policy_version"]
                entry.update(summary)
                entry["action"] = "detected" if args.detect_only else "review_required"
                if confirmed:
                    if not reviewed_source or confirmed != summary["review_id"]:
                        raise ValueError("result changed; review the current result")
                    if summary["status"] != "completed":
                        raise ValueError("partial detection cannot be exported by the agent")
                    png = export_reviewed(client, url, reviewed_source, summary)
                    entry["output_sha256"] = summary["output_sha256"]
                    name = f"masked-{index:05}.png"
                    target = args.output / name if batch else args.output
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if args.resume and target.exists() and not target.is_symlink():
                        with target.open("rb") as saved:
                            if hashlib.file_digest(saved, "sha256").hexdigest() != summary["output_sha256"]:
                                raise ValueError("output already exists with different content")
                    else:
                        published(target, png)
                    entry.update(action="exported", output=name if batch else target.name, verified=True)
            except (KeyError, OSError, ValueError, httpx.HTTPError) as error:
                if not batch:
                    parser.error(str(error) if isinstance(error, ValueError) else "masking request or export failed")
                entry.update(action="failed", error=str(error) if isinstance(error, ValueError) else "request or export failed")
            manifest["files"].append(entry)
            if args.checkpoint:
                manifest["policy_version"] = version
                published(args.checkpoint, json.dumps(manifest, indent=2).encode(), replace=True)
    manifest["files"].sort(key=lambda item: item["index"])
    manifest["policy_version"] = version
    if args.manifest:
        try:
            published(args.manifest, json.dumps(manifest, indent=2).encode())
        except OSError:
            parser.error("could not create manifest")
    if batch:
        print(json.dumps(manifest))
        if any(item["action"] == "failed" for item in manifest["files"]):
            raise SystemExit(1)
    elif not args.reviewed:
        print(json.dumps(manifest["files"][0]))


if __name__ == "__main__":
    main()
