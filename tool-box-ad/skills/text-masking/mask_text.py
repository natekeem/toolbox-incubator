"""ToolBox AI Text Masking Agent CLI & Standalone Local Streaming Runtime (`mask_text.py`).

Supports two modes of operation:
1. Standalone Local Deterministic / Hybrid Runtime (`inspect`, `plan`, `execute`, `verify`, `scan`, `mask`,
   `policy-export`, `recipe`) using `SharedMaskingEngine` & `large_file_runtime` directly on local files or
   directories (`--recursive`) without uploading large files to ToolBox Server or external LLMs.
2. Backward-compatible ToolBox Server human-gated CLI (`mask_text.py <input> <output> [--detect-only | --reviewed]`).

Security invariants:
- Never prints or logs raw file text, masked content, or auth tokens.
- Verifies SHA-256 / HMAC-SHA256 integrity and expiry on imported `MaskingPolicyBundleV1` files (`--bundle`).
- Rejects non-HTTPS remote endpoints (permits `http://127.0.0.1:*` / `http://localhost:*` for local loopback only).
- Fails closed (exit code 2) on `status != 'completed'`, non-empty `warnings`, residual verification failure, or missing `--reviewed`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

import httpx

SKILL_DIR = Path(__file__).resolve().parent
BACKEND_ROOT = SKILL_DIR.parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.masking_core.bundle_keys import verify_approved_bundle
from services.large_file_runtime import (  # noqa: E402
    SUPPORTED_EXTENSIONS,
    build_execution_plan,
    execute_and_verify_local_file,
    inspect_local_file,
    verify_local_file,
)
from services.masking_core import (  # noqa: E402
    DETECTOR_VERSION,
    OperatorSettings,
    PolicySpecV2,
    RuleSpecV2,
    build_policy_bundle,
    verify_policy_bundle_integrity,
)
from services.preset_catalog import HYDRATED_PRESET_MAP  # noqa: E402

MAX_SERVER_CHARS = 1_000_000
SUBCOMMANDS = {"inspect", "plan", "execute", "verify", "scan", "mask", "policy-export", "recipe"}


def _validate_https_or_loopback(url: str) -> str:
    clean = url.strip().rstrip("/")
    endpoint = urlsplit(clean)
    loopback = endpoint.scheme == "http" and endpoint.hostname in {"127.0.0.1", "localhost", "::1"}
    if (not endpoint.hostname or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment
            or not (endpoint.scheme == "https" or loopback)):
        raise ValueError("Endpoint must use HTTPS (or local loopback http://127.0.0.1 / http://localhost).")
    return clean


def write_new_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="", delete=False) as output:
        tmp_path = Path(output.name)
        try:
            output.write(content)
        except BaseException:
            output.close()
            tmp_path.unlink(missing_ok=True)
            raise
    try:
        if os.name == "nt":
            os.rename(tmp_path, path)
        else:
            os.link(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def _resolve_base_url() -> str:
    base = (os.getenv("TOOLBOX_BASE_URL") or "").strip().rstrip("/")
    if not base:
        direct = (os.getenv("TOOLBOX_TEXT_MASKING_URL") or "").strip().rstrip("/")
        if "/api/text-masking" in direct:
            base = direct.split("/api/text-masking", 1)[0]
    if not base:
        raise ValueError("Configure TOOLBOX_BASE_URL in environment.")
    return _validate_https_or_loopback(base)


def _resolve_legacy_endpoint(detect_only: bool) -> str:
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
    return _validate_https_or_loopback(url)


def _build_auth_headers() -> Dict[str, str]:
    token = (os.getenv("TOOLBOX_API_TOKEN") or "").strip()
    if not token:
        raise ValueError("Configure TOOLBOX_API_TOKEN in environment.")
    header_name = (os.getenv("TOOLBOX_API_KEY_HEADER") or "Authorization").strip()
    if header_name.lower() == "authorization":
        return {"Authorization": f"Bearer {token}"}
    return {header_name: token}


def _load_local_policy_v2(
    *,
    bundle_path: Optional[Path] = None,
    policy_path: Optional[Path] = None,
    presets: Sequence[str] = (),
    sensitivity: int = 65,
    allow_unsigned_local: bool = False,
) -> Tuple[PolicySpecV2, Dict[str, Any]]:
    """Load `PolicySpecV2` locally from a verified Policy Bundle, Policy JSON, or built-in Preset IDs."""
    op_defaults: Dict[str, Any] = {"default_operator": "category_label", "category_operators": {}}
    approved_only = os.getenv("MASKING_AGENT_REQUIRE_APPROVED_BUNDLE") == "1"
    if approved_only and not bundle_path:
        raise ValueError("This Agent requires an approved policy bundle")

    if bundle_path is not None:
        if not bundle_path.is_file():
            raise ValueError(f"Policy bundle file not found: {bundle_path}")
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
        local = not approved_only and allow_unsigned_local and bundle.get("integrity", {}).get("algorithm") == "sha256"
        if local:
            ok, reason = verify_policy_bundle_integrity(bundle)
            if not ok:
                raise ValueError(f"Local policy bundle verification failed: {reason}")
        else:
            verify_approved_bundle(bundle, require_current_pin=True)
        pol_v2 = PolicySpecV2.from_any(bundle["policy_v2"], policy_version=bundle.get("policy_version", "2.0.0"))
        op_defaults.update(bundle.get("operator_defaults") or {})
        return pol_v2, op_defaults

    rules: List[RuleSpecV2] = []
    seen_ids: set[str] = set()
    for pid in presets:
        if pid not in HYDRATED_PRESET_MAP:
            raise ValueError(f"Unknown preset ID: {pid}")
        for r in HYDRATED_PRESET_MAP[pid]["rules_v2"]:
            if r.id not in seen_ids:
                rules.append(r)
                seen_ids.add(r.id)

    if policy_path is not None:
        if not policy_path.is_file():
            raise ValueError(f"Policy file not found: {policy_path}")
        raw_pol = json.loads(policy_path.read_text(encoding="utf-8"))
        for r_dict in raw_pol.get("rules") or []:
            r_obj = RuleSpecV2.from_dict(r_dict)
            if r_obj.id not in seen_ids:
                rules.append(r_obj)
                seen_ids.add(r_obj.id)

    pol_v2 = PolicySpecV2(
        policy_version="local-2.0.0",
        enable_default_pii=True,
        enable_text_llm=False,
        sensitivity=sensitivity,
        rules=rules,
    )
    return pol_v2, op_defaults


def _collect_target_files(target: Path, recursive: bool) -> List[Path]:
    if target.is_file():
        return [target]
    if not target.is_dir():
        raise FileNotFoundError(f"Input path does not exist: {target}")
    pattern = "**/*" if recursive else "*"
    files = [
        p
        for p in sorted(target.glob(pattern))
        if p.is_file() and not p.is_symlink()
        and (p.suffix.lower() in SUPPORTED_EXTENSIONS or p.name.lower().startswith(".env"))
    ]
    return files


# ============================================================================
# Subcommand Handlers (`inspect`, `plan`, `execute`, `verify`, `scan`, `mask`, `policy-export`, `recipe`)
# ============================================================================

def _run_subcommand(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(prog="mask_text.py", description="ToolBox Shared Masking Core & Agent Runtime CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def _add_common_policy_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--allow-unsigned-local", action="store_true", help="accept a locally authored checksum-only bundle")
        p.add_argument("--bundle", type=Path, default=None, help="Verified MaskingPolicyBundleV1 JSON file")
        p.add_argument("--policy", type=Path, default=None, help="Policy JSON file (v1.0 or v2.0)")
        p.add_argument("--preset", action="append", default=[], dest="presets", help="Preset ID (repeatable)")
        p.add_argument("--sensitivity", type=int, default=65, help="Sensitivity knob 0..100 (mandatory rules always active)")

    # 1. inspect
    p_ins = sub.add_parser("inspect", help="Inspect file format, encoding, schema, and sensitive column risks locally")
    p_ins.add_argument("input", type=Path)
    p_ins.add_argument("--output", type=Path, default=None, help="Optional JSON output path")
    p_ins.add_argument("--format", default="auto", help="Explicit file format override")
    _add_common_policy_args(p_ins)

    # 2. plan
    p_pln = sub.add_parser("plan", help="Generate a local streaming execution & verification plan JSON")
    p_pln.add_argument("input", type=Path)
    p_pln.add_argument("plan_out", type=Path)
    p_pln.add_argument("--operator", default="category_label", help="Default masking operator")
    p_pln.add_argument("--drop-column", action="append", default=[], dest="drop_columns")
    p_pln.add_argument("--column-op", action="append", default=[], dest="column_ops", help="col=operator")
    _add_common_policy_args(p_pln)

    # 3. execute
    p_exe = sub.add_parser("execute", help="Execute an approved plan JSON locally via streaming runtime + verifier")
    p_exe.add_argument("input", type=Path)
    p_exe.add_argument("output", type=Path)
    p_exe.add_argument("--plan", type=Path, required=True, help="Approved plan JSON file")
    p_exe.add_argument("--manifest", type=Path, default=None, help="Optional output Result Manifest JSON")
    p_exe.add_argument("--reviewed", action="store_true", help="Confirm human review of the execution plan")
    _add_common_policy_args(p_exe)

    # 4. verify
    p_ver = sub.add_parser("verify", help="Deterministically re-scan a masked file for zero residual mandatory leaks")
    p_ver.add_argument("masked_file", type=Path)
    p_ver.add_argument("--operator", default="category_label")
    p_ver.add_argument("--drop-column", action="append", default=[], dest="drop_columns")
    p_ver.add_argument("--output", type=Path, default=None)
    _add_common_policy_args(p_ver)

    # 5. scan (file or directory)
    p_scn = sub.add_parser("scan", help="Scan a local file or directory and emit a raw-text-free JSON detection manifest")
    p_scn.add_argument("input", type=Path)
    p_scn.add_argument("report_out", type=Path)
    p_scn.add_argument("--recursive", action="store_true")
    _add_common_policy_args(p_scn)

    # 6. mask (local streaming file or directory + manifest)
    p_msk = sub.add_parser("mask", help="Mask a local file or directory locally with streaming execution & full verification")
    p_msk.add_argument("input", type=Path)
    p_msk.add_argument("output", type=Path)
    p_msk.add_argument("--operator", default="category_label")
    p_msk.add_argument("--drop-column", action="append", default=[], dest="drop_columns")
    p_msk.add_argument("--recursive", action="store_true")
    p_msk.add_argument("--manifest", type=Path, default=None)
    p_msk.add_argument("--reviewed", action="store_true")
    _add_common_policy_args(p_msk)

    # 7. policy-export
    p_exp = sub.add_parser("policy-export", help="Fetch approved Policy Bundle from ToolBox Server or export local preset bundle")
    p_exp.add_argument("bundle_out", type=Path)
    p_exp.add_argument("--offline-local", action="store_true", help="Build bundle locally from --preset/--policy without HTTP")
    p_exp.add_argument("--policy-id", action="append", default=[], dest="policy_ids")
    p_exp.add_argument("--preset", action="append", default=[], dest="presets")
    p_exp.add_argument("--policy", type=Path, default=None)
    p_exp.add_argument("--operator", default="category_label")
    p_exp.add_argument("--ttl-hours", type=int, default=24)

    # 8. recipe
    p_rec = sub.add_parser("recipe", help="Apply a saved Masking Recipe JSON (or server Recipe ID) to a local file/directory")
    p_rec.add_argument("input", type=Path)
    p_rec.add_argument("output", type=Path)
    p_rec.add_argument("--recipe-file", type=Path, default=None)
    p_rec.add_argument("--recipe-id", default="")
    p_rec.add_argument("--allow-unsigned-local", action="store_true")
    p_rec.add_argument("--bundle", type=Path, default=None)
    p_rec.add_argument("--recursive", action="store_true")
    p_rec.add_argument("--manifest", type=Path, default=None)
    p_rec.add_argument("--reviewed", action="store_true")

    args = parser.parse_args(argv)

    try:
        manifest_path = getattr(args, "manifest", None)
        if manifest_path is not None and (
            manifest_path.exists() or manifest_path.is_symlink() or manifest_path.resolve() == args.output.resolve()
        ):
            raise ValueError("Use a new manifest path distinct from the output")
        if args.cmd == "policy-export":
            if args.offline_local:
                pol_v2, _ = _load_local_policy_v2(policy_path=args.policy, presets=args.presets)
                bundle = build_policy_bundle(
                    pol_v2,
                    bundle_id="bnd-local-export",
                    sources=["builtin"] + [f"preset:{p}" for p in args.presets],
                    operator_settings=OperatorSettings.from_legacy_mask_style(operator=args.operator),
                    ttl_hours=args.ttl_hours,
                )
            else:
                base_url = _resolve_base_url()
                headers = _build_auth_headers()
                with httpx.Client(timeout=30.0, follow_redirects=False, trust_env=False) as client:
                    resp = client.post(
                        f"{base_url}/api/masking-policies/bundle",
                        headers=headers,
                        json={
                            "include_user_defaults": True,
                            "preset_ids": list(args.presets),
                            "policy_ids": list(args.policy_ids),
                            "default_operator": args.operator,
                            "ttl_hours": args.ttl_hours,
                        },
                    )
                    resp.raise_for_status()
                    bundle = resp.json()["data"]["bundle"]
                verify_approved_bundle(bundle)

            write_new_text(args.bundle_out, json.dumps(bundle, ensure_ascii=False, indent=2))
            sys.stdout.write(f"POLICY_BUNDLE_EXPORTED id={bundle['bundle_id']} sha256={bundle['integrity']['payload_sha256']}\n")
            return 0

        if args.cmd == "inspect":
            pol_v2, _ = _load_local_policy_v2(
                bundle_path=args.bundle, allow_unsigned_local=args.allow_unsigned_local,
                policy_path=args.policy,
                presets=args.presets,
                sensitivity=args.sensitivity,
            )
            rep = inspect_local_file(args.input, pol_v2, explicit_format=args.format)
            if args.output:
                write_new_text(args.output, json.dumps(rep, ensure_ascii=False, indent=2))
            sys.stdout.write(
                f"INSPECT_COMPLETED format={rep['detected_format']} encoding={rep['encoding']} categories={len(rep['sample_category_counts'])}\n"
            )
            return 0

        if args.cmd == "plan":
            pol_v2, op_def = _load_local_policy_v2(
                bundle_path=args.bundle, allow_unsigned_local=args.allow_unsigned_local,
                policy_path=args.policy,
                presets=args.presets,
                sensitivity=args.sensitivity,
            )
            ins = inspect_local_file(args.input, pol_v2)
            col_ops: Dict[str, str] = {}
            for item in args.column_ops:
                if "=" in item:
                    k, v = item.split("=", 1)
                    col_ops[k.strip()] = v.strip()
            plan = build_execution_plan(
                ins,
                pol_v2,
                default_operator=args.operator or op_def.get("default_operator", "category_label"),
                category_operators=op_def.get("category_operators"),
                drop_columns=args.drop_columns,
                column_operators=col_ops,
                sensitivity=args.sensitivity,
            )
            write_new_text(args.plan_out, json.dumps(plan, ensure_ascii=False, indent=2))
            sys.stdout.write(f"PLAN_WRITTEN format={plan['detected_format']} strategy={plan['streaming_strategy']}\n")
            return 0

        if args.cmd == "execute":
            if not args.reviewed:
                sys.stderr.write("ERROR: Pass --reviewed after inspecting the execution plan JSON.\n")
                return 2
            pol_v2, _ = _load_local_policy_v2(
                bundle_path=args.bundle, allow_unsigned_local=args.allow_unsigned_local,
                policy_path=args.policy,
                presets=args.presets,
                sensitivity=args.sensitivity,
            )
            plan = json.loads(args.plan.read_text(encoding="utf-8"))
            manifest = execute_and_verify_local_file(args.input, args.output, pol_v2, plan)
            if args.manifest:
                write_new_text(args.manifest, json.dumps(manifest, ensure_ascii=False, indent=2))
            sys.stdout.write(
                f"EXECUTE_VERIFIED status={manifest['status']} detections={manifest['detection_count']} verified_clean={manifest['verified_clean']}\n"
            )
            return 0

        if args.cmd == "verify":
            pol_v2, _ = _load_local_policy_v2(
                bundle_path=args.bundle, allow_unsigned_local=args.allow_unsigned_local,
                policy_path=args.policy,
                presets=args.presets,
                sensitivity=args.sensitivity,
            )
            rep = verify_local_file(args.masked_file, pol_v2, applied_operator=args.operator, dropped_columns=args.drop_columns)
            if args.output:
                write_new_text(args.output, json.dumps(rep, ensure_ascii=False, indent=2))
            sys.stdout.write(
                f"VERIFY_RESULT verified_clean={rep['verified_clean']} residual={rep['residual_detection_count']}\n"
            )
            return 0 if rep["verified_clean"] else 2

        if args.cmd == "scan":
            pol_v2, _ = _load_local_policy_v2(
                bundle_path=args.bundle, allow_unsigned_local=args.allow_unsigned_local,
                policy_path=args.policy,
                presets=args.presets,
                sensitivity=args.sensitivity,
            )
            files = _collect_target_files(args.input, args.recursive)
            reports = []
            for index, source in enumerate(files, 1):
                info = inspect_local_file(source, pol_v2)
                reports.append({
                    "index": index, "detected_format": info["detected_format"], "encoding": info["encoding"],
                    "sample_category_counts": info["sample_category_counts"],
                })
            summary = {
                "stage": "scan_manifest",
                "file_count": len(reports),
                "detector_version": DETECTOR_VERSION,
                "policy_version": pol_v2.policy_version,
                "files": reports,
            }
            write_new_text(args.report_out, json.dumps(summary, ensure_ascii=False, indent=2))
            sys.stdout.write(f"SCAN_MANIFEST_WRITTEN files={len(reports)}\n")
            return 0

        if args.cmd in ("mask", "recipe"):
            if not args.reviewed:
                sys.stderr.write("ERROR: Pass --reviewed to confirm human review gate before writing masked files.\n")
                return 2

            recipe_cfg: Dict[str, Any] = {}
            if args.cmd == "recipe":
                if args.recipe_file:
                    recipe_cfg = json.loads(args.recipe_file.read_text(encoding="utf-8"))
                elif args.recipe_id:
                    base_url = _resolve_base_url()
                    headers = _build_auth_headers()
                    with httpx.Client(timeout=30.0, follow_redirects=False, trust_env=False) as client:
                        r = client.get(f"{base_url}/api/masking-policies/recipes/{args.recipe_id}", headers=headers)
                        r.raise_for_status()
                        recipe_cfg = r.json()["data"]
                else:
                    raise ValueError("Provide --recipe-file or --recipe-id for recipe subcommand.")

            presets = recipe_cfg.get("preset_ids", getattr(args, "presets", []))
            sens = int(recipe_cfg.get("sensitivity", getattr(args, "sensitivity", 65)))
            pol_v2, op_def = _load_local_policy_v2(
                bundle_path=args.bundle, allow_unsigned_local=args.allow_unsigned_local,
                policy_path=getattr(args, "policy", None),
                presets=presets,
                sensitivity=sens,
            )
            default_op = recipe_cfg.get("default_operator") or getattr(args, "operator", None) or op_def.get("default_operator", "category_label")
            cat_ops = recipe_cfg.get("category_operators") or op_def.get("category_operators") or {}
            drop_cols = recipe_cfg.get("drop_columns") or getattr(args, "drop_columns", [])
            col_ops = recipe_cfg.get("column_operators") or {}
            in_fmt = recipe_cfg.get("input_format", "auto")

            if args.input.is_dir():
                files = _collect_target_files(args.input, args.recursive)
                if args.output.resolve().is_relative_to(args.input.resolve()):
                    raise ValueError("Choose an output directory outside the input tree")
                destinations = [
                    args.output / f"masked-{index:04d}{'.env' if source.name.lower().startswith('.env') else source.suffix.lower()}"
                    for index, source in enumerate(files, 1)
                ]
                if any(path.exists() or path.is_symlink() for path in destinations):
                    raise ValueError("A planned output already exists")
                if args.manifest and args.manifest.resolve() in {path.resolve() for path in destinations}:
                    raise ValueError("The manifest conflicts with a planned output")
                args.output.mkdir(parents=True, exist_ok=True)
                file_manifests: List[Dict[str, Any]] = []
                for f_in, f_out in zip(files, destinations):
                    ins = inspect_local_file(f_in, pol_v2, explicit_format=in_fmt)
                    plan = build_execution_plan(
                        ins,
                        pol_v2,
                        default_operator=default_op,
                        category_operators=cat_ops,
                        drop_columns=drop_cols,
                        column_operators=col_ops,
                        sensitivity=sens,
                    )
                    m_res = execute_and_verify_local_file(f_in, f_out, pol_v2, plan)
                    m_res["relative_path"] = f_out.name
                    file_manifests.append(m_res)
                manifest_out: Dict[str, Any] = {
                    "mode": "directory_batch",
                    "status": "completed",
                    "verified_clean": all(x["verified_clean"] for x in file_manifests),
                    "file_count": len(file_manifests),
                    "total_detections": sum(x["detection_count"] for x in file_manifests),
                    "files": file_manifests,
                }
            else:
                ins = inspect_local_file(args.input, pol_v2, explicit_format=in_fmt)
                plan = build_execution_plan(
                    ins,
                    pol_v2,
                    default_operator=default_op,
                    category_operators=cat_ops,
                    drop_columns=drop_cols,
                    column_operators=col_ops,
                    sensitivity=sens,
                )
                manifest_out = execute_and_verify_local_file(args.input, args.output, pol_v2, plan)

            if args.manifest:
                write_new_text(args.manifest, json.dumps(manifest_out, ensure_ascii=False, indent=2))
            sys.stdout.write(
                f"LOCAL_MASK_VERIFIED status=completed verified_clean={manifest_out['verified_clean']}\n"
            )
            return 0

    except Exception as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 2
    return 0


# ============================================================================
# Legacy Positional CLI Mode (`mask_text.py <input> <output> [--detect-only | --reviewed]`)
# ============================================================================

def _run_legacy_server_cli(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="ToolBox AI Text Masking human-gated CLI")
    parser.add_argument("input", type=Path, help="Path to UTF-8 input text file")
    parser.add_argument("output", type=Path, help="Path to output file")
    parser.add_argument("--policy", type=Path, default=None, help="Optional path to policy.schema.json (v1.0) JSON file")
    parser.add_argument("--preset", action="append", default=[], dest="presets", help="Preset ID to include (repeatable)")
    parser.add_argument("--policy-id", action="append", default=[], dest="policy_ids", help="Saved personal policy ID to include (repeatable)")
    parser.add_argument("--no-user-defaults", action="store_true")
    parser.add_argument(
        "--mask-style",
        choices=["category_tag", "redact_blocks", "fixed_redacted", "asterisk", "pseudonym"],
        default="category_tag",
    )
    parser.add_argument("--operator", default=None, help="Optional Phase 3 operator name")
    parser.add_argument("--mode", choices=["fast", "balanced", "ai_precision"], default=None)
    parser.add_argument("--sensitivity", type=int, default=65)
    parser.add_argument("--detect-only", action="store_true")
    parser.add_argument("--reviewed", action="store_true")
    args = parser.parse_args(argv)

    if not args.detect_only and not args.reviewed:
        sys.stderr.write("ERROR: Human review gate required. Run --detect-only first, then pass --reviewed after review.\n")
        return 2

    try:
        endpoint = _resolve_legacy_endpoint(args.detect_only)
        headers = _build_auth_headers()
    except ValueError as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 2

    if not args.input.is_file():
        sys.stderr.write("ERROR: Input file does not exist.\n")
        return 2

    if args.input.resolve() == args.output.resolve() or args.output.exists() or args.output.is_symlink():
        sys.stderr.write("ERROR: Use a new output path.\n")
        return 2
    raw_text = args.input.read_text(encoding="utf-8")
    if len(raw_text) > MAX_SERVER_CHARS:
        sys.stderr.write(f"ERROR: Input text exceeds {MAX_SERVER_CHARS} Unicode code points. Use `mask_text.py mask` local streaming mode.\n")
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
        "sensitivity": args.sensitivity,
    }
    if args.operator:
        payload["operator"] = args.operator
    if args.mode:
        payload["detection_mode"] = args.mode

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
        try:
            write_new_text(args.output, json.dumps(report, ensure_ascii=False, indent=2))
        except OSError:
            sys.stderr.write("ERROR: Could not publish a new review report.\n")
            return 2
        sys.stdout.write(
            f"DETECT_REPORT_WRITTEN status={report['status']} detections={report['detection_count']} warnings={len(report['warnings'])}\n"
        )
        return 0 if report["status"] == "completed" and not report["warnings"] else 3

    warnings = data.get("warnings") or []
    if data.get("status") != "completed" or warnings:
        sys.stderr.write(
            f"ERROR: Automated output blocked (status={data.get('status')}, warnings={','.join(warnings) or 'none'}). "
            "Inspect in ToolBox UI before manual handling.\n"
        )
        return 2

    try:
        review = {
            "analysis": payload, "checked": True, "review_receipt": data["review_receipt"],
            "edits": [
                {key: hit[key] for key in ("utf16_start", "utf16_end", "replacement")}
                for hit in data["detections"]
            ],
        }
        with httpx.Client(timeout=60.0, follow_redirects=False, trust_env=False) as client:
            response = client.post(endpoint.removesuffix("/mask") + "/export", headers=headers, json=review)
            response.raise_for_status()
            masked_text = response.json()["data"]["masked_text"]
        if not isinstance(masked_text, str) or args.input.read_text(encoding="utf-8") != raw_text:
            raise ValueError("unexpected reviewed result or input changed")
        write_new_text(args.output, masked_text)
    except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError):
        sys.stderr.write("ERROR: Could not authorize or publish the reviewed output.\n")
        return 2
    sys.stdout.write(
        f"MASKED_OUTPUT_WRITTEN status=completed detections={data.get('detection_count', 0)} requires_review=true\n"
    )
    return 0


def main(argv: List[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] in SUBCOMMANDS:
        return _run_subcommand(raw_args)
    return _run_legacy_server_cli(raw_args)


if __name__ == "__main__":
    raise SystemExit(main())
