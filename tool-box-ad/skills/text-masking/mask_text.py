"""Human-gated AI Text Masking CLI client for ToolBox (`/api/text-masking`).

Security guarantees:
- Reads credentials strictly from environment variables (`TOOLBOX_API_TOKEN`, `TOOLBOX_BASE_URL` / `TOOLBOX_TEXT_MASKING_URL`).
- Never prints or logs raw input text, masked content, or tokens.
- Rejects non-HTTPS remote endpoints (permits `http://127.0.0.1:*` / `http://localhost:*` for local loopback verification only).
- Requires `--reviewed` before writing masked output; fails closed (exit code 2) on `status != 'completed'`, non-empty `warnings`, SHA-256 mismatch, or HTTP error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx

MAX_CHARS = 200_000


def _resolve_endpoint(detect_only: bool) -> str:
    direct = (os.getenv("TOOLBOX_TEXT_MASKING_URL") or "").strip().rstrip("/")
    base = (os.getenv("TOOLBOX_BASE_URL") or "").strip().rstrip("/")

    if direct:
        if detect_only and direct.endswith("/mask"):
            url = direct[:-5] + "/detect"
        elif not detect_only and direct.endswith("/detect"):
            url = direct[:-7] + "/mask"
        elif direct.endswith(("/mask", "/detect")):
            url = direct
        else:
            url = f"{direct}/{'detect' if detect_only else 'mask'}"
    elif base:
        url = f"{base}/api/text-masking/{'detect' if detect_only else 'mask'}"
    else:
        raise ValueError("Configure TOOLBOX_BASE_URL or TOOLBOX_TEXT_MASKING_URL in environment.")

    if not url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
        raise ValueError("Endpoint must use HTTPS (or local loopback http://127.0.0.1 / http://localhost).")
    return url


def _build_auth_headers() -> Dict[str, str]:
    token = (os.getenv("TOOLBOX_API_TOKEN") or "").strip()
    if not token:
        raise ValueError("Configure TOOLBOX_API_TOKEN in environment.")
    header_name = (os.getenv("TOOLBOX_API_KEY_HEADER") or "Authorization").strip()
    if header_name.lower() == "authorization":
        return {"Authorization": f"Bearer {token}"}
    return {header_name: token}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ToolBox AI Text Masking human-gated CLI")
    parser.add_argument("input", type=Path, help="Path to UTF-8 input text file")
    parser.add_argument("output", type=Path, help="Path to output file (JSON report for --detect-only, UTF-8 text for --reviewed)")
    parser.add_argument("--policy", type=Path, default=None, help="Optional path to policy.schema.json (v1.0) JSON file")
    parser.add_argument("--preset", action="append", default=[], dest="presets", help="Preset ID to include (repeatable)")
    parser.add_argument("--policy-id", action="append", default=[], dest="policy_ids", help="Saved personal policy ID to include (repeatable)")
    parser.add_argument("--no-user-defaults", action="store_true", help="Do not automatically include personal default policies")
    parser.add_argument(
        "--mask-style",
        choices=["category_tag", "redact_blocks", "fixed_redacted"],
        default="category_tag",
        help="Replacement token format",
    )
    parser.add_argument("--detect-only", action="store_true", help="Run detection only and write raw-text-free JSON metadata report")
    parser.add_argument("--reviewed", action="store_true", help="Confirm human review before writing masked text artifact")
    args = parser.parse_args(argv)

    if not args.detect_only and not args.reviewed:
        sys.stderr.write("ERROR: Human review gate required. Run --detect-only first, then pass --reviewed after review.\n")
        return 2

    try:
        endpoint = _resolve_endpoint(args.detect_only)
        headers = _build_auth_headers()
    except ValueError as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 2

    if not args.input.is_file():
        sys.stderr.write("ERROR: Input file does not exist.\n")
        return 2

    raw_text = args.input.read_text(encoding="utf-8")
    if len(raw_text) > MAX_CHARS:
        sys.stderr.write(f"ERROR: Input text exceeds {MAX_CHARS} Unicode code points.\n")
        return 2

    inline_policy: Dict[str, Any] | None = None
    if args.policy is not None:
        if not args.policy.is_file():
            sys.stderr.write("ERROR: Policy JSON file does not exist.\n")
            return 2
        inline_policy = json.loads(args.policy.read_text(encoding="utf-8"))

    payload: Dict[str, Any] = {
        "text": raw_text,
        "include_user_defaults": not args.no_user_defaults,
        "preset_ids": list(args.presets),
        "policy_ids": list(args.policy_ids),
        "policy": inline_policy,
        "mask_style": args.mask_style,
    }

    try:
        with httpx.Client(timeout=60.0, follow_redirects=False, trust_env=False) as client:
            resp = client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            envelope = resp.json()
    except httpx.HTTPStatusError as exc:
        sys.stderr.write(f"ERROR: Text masking API returned HTTP {exc.response.status_code}.\n")
        return 2
    except Exception:
        sys.stderr.write("ERROR: Text masking API request failed.\n")
        return 2

    if not isinstance(envelope, dict) or envelope.get("success") is not True or not isinstance(envelope.get("data"), dict):
        sys.stderr.write("ERROR: Unexpected API response envelope.\n")
        return 2

    data = envelope["data"]
    expected_sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    actual_sha256 = (data.get("text_meta") or {}).get("sha256")
    if actual_sha256 != expected_sha256:
        sys.stderr.write("ERROR: Input SHA-256 verification failed.\n")
        return 2

    if data.get("requires_review") is not True:
        sys.stderr.write("ERROR: Invalid safety contract (requires_review must be true).\n")
        return 2

    if args.detect_only:
        report = {
            "status": data.get("status"),
            "requires_review": True,
            "detection_count": data.get("detection_count", 0),
            "warnings": data.get("warnings", []),
            "policy_sources": data.get("policy_sources", []),
            "text_meta": data.get("text_meta", {}),
            "detections": data.get("detections", []),
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.stdout.write(
            f"DETECT_REPORT_WRITTEN status={report['status']} detections={report['detection_count']} warnings={len(report['warnings'])}\n"
        )
        return 0 if report["status"] == "completed" and not report["warnings"] else 3

    # Release mode (`--reviewed`): fail closed on partial status or any warning
    warnings = data.get("warnings") or []
    if data.get("status") != "completed" or warnings:
        sys.stderr.write(
            f"ERROR: Automated output blocked (status={data.get('status')}, warnings={','.join(warnings) or 'none'}). "
            "Inspect in ToolBox UI before manual handling.\n"
        )
        return 2

    masked_text = data.get("masked_text")
    if not isinstance(masked_text, str):
        sys.stderr.write("ERROR: Masked output missing from response.\n")
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(masked_text, encoding="utf-8")
    sys.stdout.write(
        f"MASKED_OUTPUT_WRITTEN status=completed detections={data.get('detection_count', 0)} requires_review=true\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
