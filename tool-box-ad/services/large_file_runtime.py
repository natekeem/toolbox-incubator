"""Large-File & Structured Tabular Masking Runtime: Inspect -> Plan -> Execute -> Verify (Sections 15 & 16).

Supported verified formats:
- `txt`, `log`, `md` (Markdown incl. `[label](url)` links & `<!-- HTML comments -->`), `code` (`.py`, `.js`, `.ts`, `.env`, `.yaml`, `.yml`, `.ini`, `.toml`, `.sql`, `.sh`)
- `csv`, `tsv` (RFC 4180 quote-preserving, multi-line cells, column header PII detection, column-level drop/masking, Spreadsheet Formula Injection protection)
- `json`, `jsonl` (recursive nested object & array traversal without corrupting JSON syntax)

Explicitly unsupported complex binary containers (`.xlsx`, `.pdf`, `.docx`):
- Refuses to claim safe text-only masking because hidden sheets, comments, formulas, revision history,
  embedded metadata, and hidden text streams require dedicated binary document sanitization.

Streaming & Memory Guarantees:
- Processes arbitrarily large `.txt`/`.log`/`.csv`/`.tsv`/`.jsonl` files record-by-record or with an
  overlapping chunk boundary buffer (`CHUNK_CHARS = 65_536`, `OVERLAP_CHARS = 512`) to preserve
  local context for boundary-spanning detections. JSON arrays are decoded one value at a time.
- Always runs a full-output deterministic `ResultVerifier` pass and blocks automated release on residual leak.
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from services.masking_core.normalizer import normalize_for_detection
from services.masking_core.operators import EphemeralPseudonymSession, compute_operator_replacement
from services.masking_core.recognizers.deterministic import (
    SENSITIVE_COLUMN_TAXONOMY,
    evaluate_policy_deterministic_rules,
)
from services.masking_core.recognizers.pii_recognizers import run_default_pii_recognizers
from services.masking_core.span_resolver import fuse_and_resolve_spans
from services.masking_core.types import DETECTOR_VERSION, OperatorName, OperatorSettings, PolicySpecV2
from services.masking_core.verifier import verify_masked_output
from services.rule_builder_service import generalize_token_shape

SUPPORTED_EXTENSIONS: Dict[str, str] = {
    ".txt": "txt",
    ".log": "log",
    ".csv": "csv",
    ".tsv": "tsv",
    ".json": "json",
    ".jsonl": "jsonl",
    ".ndjson": "jsonl",
    ".md": "markdown",
    ".markdown": "markdown",
    ".py": "code",
    ".js": "code",
    ".jsx": "code",
    ".ts": "code",
    ".tsx": "code",
    ".java": "code",
    ".go": "code",
    ".rs": "code",
    ".c": "code",
    ".cpp": "code",
    ".sql": "code",
    ".sh": "code",
    ".ps1": "code",
    ".env": "code",
    ".yaml": "code",
    ".yml": "code",
    ".toml": "code",
    ".ini": "code",
    ".cfg": "code",
    ".conf": "code",
    ".xml": "code",
    ".html": "markdown",
}

UNSUPPORTED_BINARY_CONTAINERS: Set[str] = {".xlsx", ".xls", ".pdf", ".docx", ".doc", ".pptx", ".hwp", ".hwpx"}

FORMULA_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t=", "\r=")

STREAM_CHUNK_CHARS = 65_536
STREAM_OVERLAP_CHARS = 512
MAX_JSON_VALUE_CHARS = 64 * 1024 * 1024


def detect_file_encoding(raw_bytes: bytes) -> Tuple[str, bool]:
    """Detect UTF-8, UTF-8-BOM (`utf-8-sig`), or Korean legacy `cp949` / `euc-kr` cleanly."""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", True
    try:
        raw_bytes.decode("utf-8")
        return "utf-8", False
    except UnicodeDecodeError:
        pass
    for enc in ("cp949", "euc-kr"):
        try:
            raw_bytes.decode(enc)
            return enc, False
        except UnicodeDecodeError:
            continue
    return "utf-8", False


def detect_format_from_path_or_sample(path: Optional[Path], sample_text: str, explicit_format: str = "auto") -> str:
    if explicit_format and explicit_format != "auto":
        return explicit_format.lower()
    if path is not None:
        ext = path.suffix.lower()
        if ext in UNSUPPORTED_BINARY_CONTAINERS:
            raise ValueError(
                f"지원하지 않는 복합 문서 형식({ext})입니다: 숨김 시트·주석·수식·메타데이터·숨겨진 텍스트 레이어의 완전 비식별화가 검증되지 않은 형식은 안전한 텍스트 마스킹 대상으로 처리하지 않습니다."
            )
        if ext in SUPPORTED_EXTENSIONS:
            return SUPPORTED_EXTENSIONS[ext]
        if path.name.lower().startswith(".env"):
            return "code"

    stripped = sample_text.lstrip()
    if stripped.startswith(("{", "[")):
        lines = [ln.strip() for ln in stripped.splitlines()[:5] if ln.strip()]
        if len(lines) >= 2 and all(ln.startswith("{") and ln.endswith("}") for ln in lines):
            return "jsonl"
        return "json"
    first_line = stripped.splitlines()[0] if stripped else ""
    if first_line.count("\t") >= 2:
        return "tsv"
    if first_line.count(",") >= 2 and len(stripped.splitlines()) >= 2:
        return "csv"
    return "txt"


def inspect_filename_sensitivity(filename: str, policy_v2: PolicySpecV2) -> List[str]:
    """Check whether the filename itself exposes PII, employee IDs, or project codenames."""
    if not filename:
        return []
    nv = normalize_for_detection(filename)
    hits = evaluate_policy_deterministic_rules(nv, policy_v2.rules)
    if policy_v2.enable_default_pii:
        hits.extend(run_default_pii_recognizers(nv))
    return sorted({h.category for h in hits})


def classify_column_sensitivity(header_name: str, sample_values: Sequence[str], policy_v2: PolicySpecV2) -> Dict[str, Any]:
    """Classify whether a table column is sensitive via header taxonomy + value sampling + shape inference."""
    h_clean = header_name.strip()
    h_low = h_clean.lower().replace(" ", "").replace("_", "").replace("-", "")

    # Check if header string ITSELF contains actual PII (e.g. headerless CSV where row 1 is data `홍길동,010-1234-5678`!)
    hdr_nv = normalize_for_detection(h_clean)
    hdr_hits = evaluate_policy_deterministic_rules(hdr_nv, policy_v2.rules)
    if policy_v2.enable_default_pii:
        hdr_hits.extend(run_default_pii_recognizers(hdr_nv))
    header_itself_sensitive = len(hdr_hits) > 0

    matched_cat: Optional[str] = None
    mandatory = False
    reason = ""

    for cat, kws, is_mand in SENSITIVE_COLUMN_TAXONOMY:
        for kw in kws:
            kw_c = kw.lower().replace(" ", "").replace("_", "").replace("-", "")
            if h_low == kw_c or (len(kw_c) >= 3 and kw_c in h_low):
                matched_cat = cat
                mandatory = is_mand
                reason = f"header_match:{kw}"
                break
        if matched_cat:
            break

    # Sample value scan
    non_empty_vals = [v.strip() for v in sample_values if v and v.strip()][:30]
    val_hit_cats: Dict[str, int] = {}
    formula_risk_count = 0
    for val in non_empty_vals:
        if val.startswith(FORMULA_DANGEROUS_PREFIXES) and len(val) > 1 and not val[1:].isdigit():
            formula_risk_count += 1
        nv = normalize_for_detection(val)
        vh = evaluate_policy_deterministic_rules(nv, policy_v2.rules)
        if policy_v2.enable_default_pii:
            vh.extend(run_default_pii_recognizers(nv))
        for item in vh:
            val_hit_cats[item.category] = val_hit_cats.get(item.category, 0) + 1
            if item.mandatory:
                mandatory = True

    if not matched_cat and val_hit_cats:
        top_cat = max(val_hit_cats.items(), key=lambda kv: kv[1])[0]
        hit_ratio = val_hit_cats[top_cat] / max(1, len(non_empty_vals))
        if hit_ratio >= 0.25 or val_hit_cats[top_cat] >= 2:
            matched_cat = top_cat
            reason = f"value_pattern:{top_cat}({val_hit_cats[top_cat]}/{len(non_empty_vals)})"

    shapes = list(dict.fromkeys(generalize_token_shape(v) for v in non_empty_vals[:5]))
    recommended_op: str = (
        "asterisk" if mandatory else ("pseudonym" if matched_cat in ("person_name", "employee_id", "project_id", "equipment_id") else "category_label")
    )

    return {
        "column_name": h_clean,
        "recommended_sensitive": bool(matched_cat or header_itself_sensitive),
        "category": matched_cat or (hdr_hits[0].category if hdr_hits else ""),
        "mandatory": mandatory,
        "header_contains_sensitive_value": header_itself_sensitive,
        "formula_injection_candidates": formula_risk_count,
        "reason": reason or ("header_contains_pii" if header_itself_sensitive else "none"),
        "sample_shapes": shapes,
        "recommended_operator": recommended_op if (matched_cat or header_itself_sensitive) else "keep",
    }


def sanitize_spreadsheet_formula(cell_val: str) -> Tuple[str, bool]:
    """Prevent Spreadsheet Formula Injection (`=CMD|...`, `@SUM(...)`, `+HYPERLINK(...)`) in exported CSV/TSV."""
    if not cell_val:
        return cell_val, False
    if cell_val[0] in ("=", "+", "@") or (cell_val.startswith("-") and len(cell_val) > 1 and not cell_val[1].isdigit()):
        return "'" + cell_val, True
    return cell_val, False


def _mask_scalar_text_sync(
    text: str,
    policy_v2: PolicySpecV2,
    op_settings: OperatorSettings,
    sensitivity: int,
    pseudo_session: Optional[EphemeralPseudonymSession] = None,
) -> Tuple[str, List[Dict[str, Any]]]:
    if not text:
        return text, []
    nv = normalize_for_detection(text)
    hits = evaluate_policy_deterministic_rules(nv, policy_v2.rules)
    hits.extend(run_default_pii_recognizers(
        nv, disabled_optional_ids=set(policy_v2.disabled_optional_pii_ids),
        mandatory_only=not policy_v2.enable_default_pii,
    ))
    masked, spans = fuse_and_resolve_spans(
        text,
        hits,
        sensitivity=sensitivity,
        operator_settings=op_settings,
        policy_version=policy_v2.policy_version,
    )
    # If a shared cross-row `pseudo_session` is supplied for consistent pseudonymization across an entire CSV/JSONL file:
    if pseudo_session is not None and op_settings.default_operator == "pseudonym" and spans:
        pieces: List[str] = []
        cursor = 0
        for sp in spans:
            if sp.start > cursor:
                pieces.append(text[cursor : sp.start])
            raw_sl = text[sp.start : sp.end]
            rep, eff_op = compute_operator_replacement(
                raw_sl,
                sp.category,
                forbid_partial_or_reversible=sp.forbid_partial_or_reversible,
                settings=op_settings,
                pseudo_session=pseudo_session,
            )
            sp.replacement = rep
            sp.applied_operator = eff_op
            pieces.append(rep)
            cursor = sp.end
        if cursor < len(text):
            pieces.append(text[cursor:])
        masked = "".join(pieces)
    return masked, [sp.to_public_dict() for sp in spans]


# ============================================================================
# Tabular (CSV / TSV) In-Memory Preview & Plan Execution (Web Table UX + CLI)
# ============================================================================

def inspect_tabular_text(
    raw_text: str,
    policy_v2: PolicySpecV2,
    *,
    delimiter: Optional[str] = None,
    max_preview_rows: int = 50,
) -> Dict[str, Any]:
    """Parse bounded sample of CSV/TSV text without rendering huge files into browser DOM."""
    first_line = raw_text.splitlines()[0] if raw_text else ""
    delim = delimiter or ("\t" if first_line.count("\t") > first_line.count(",") else ",")
    reader = csv.reader(io.StringIO(raw_text), delimiter=delim)

    try:
        headers = next(reader)
    except StopIteration:
        return {"format": "tsv" if delim == "\t" else "csv", "headers": [], "total_rows": 0, "preview_rows": [], "columns": []}

    preview_rows: List[List[str]] = []
    col_samples: List[List[str]] = [[] for _ in headers]
    total_rows = 0

    for row in reader:
        total_rows += 1
        padded = (list(row) + [""] * max(0, len(headers) - len(row)))[:len(headers)]
        if len(preview_rows) < max_preview_rows:
            preview_rows.append(padded)
        if total_rows <= 40:
            for c_idx, val in enumerate(padded):
                col_samples[c_idx].append(val)

    col_profiles = [
        {
            "column_index": idx,
            **classify_column_sensitivity(h, col_samples[idx], policy_v2),
        }
        for idx, h in enumerate(headers)
    ]

    return {
        "format": "tsv" if delim == "\t" else "csv",
        "delimiter": delim,
        "headers": headers,
        "total_rows": total_rows,
        "preview_row_count": len(preview_rows),
        "preview_rows": preview_rows,
        "columns": col_profiles,
    }


def apply_tabular_masking_plan(
    raw_text: str,
    policy_v2: PolicySpecV2,
    *,
    delimiter: Optional[str] = None,
    drop_columns: Sequence[str] = (),
    column_operators: Optional[Dict[str, str]] = None,
    mask_all_in_columns: Sequence[str] = (),
    selected_cells: Sequence[Dict[str, int]] = (),
    default_operator: str = "category_label",
    sensitivity: int = 65,
    neutralize_formulas: bool = True,
    column_plans: Sequence[Dict[str, Any]] = (),
) -> Dict[str, Any]:
    """Apply column drop, full-column masking, cell-specific masking, and inline PII detection while preserving RFC 4180 CSV/TSV."""
    first_line = raw_text.splitlines()[0] if raw_text else ""
    delim = delimiter or ("\t" if first_line.count("\t") > first_line.count(",") else ",")
    line_terminator = "\r\n"

    reader = csv.reader(io.StringIO(raw_text), delimiter=delim, strict=True)
    try:
        headers = next(reader)
    except StopIteration:
        return {"masked_text": "", "headers": [], "rows_processed": 0, "masked_cell_count": 0, "formula_sanitized_count": 0}

    drop_set = {c.strip().lower() for c in drop_columns if c and c.strip()}
    full_mask_set = {c.strip().lower() for c in mask_all_in_columns if c and c.strip()}
    col_op_map = {k.strip().lower(): v for k, v in (column_operators or {}).items() if k and v}
    cell_set: Set[Tuple[int, int]] = {
        (int(item["row"]), int(item["col"]))
        for item in selected_cells
        if "row" in item and "col" in item
    }

    indexed = {plan["index"]: plan for plan in column_plans}
    if len(indexed) != len(column_plans) or any(not 0 <= index < len(headers) for index in indexed):
        raise ValueError("Invalid column references")
    keep_indices = [
        idx for idx, h in enumerate(headers)
        if h.strip().lower() not in drop_set and indexed.get(idx, {}).get("action") != "drop"
    ]
    if not keep_indices:
        raise ValueError("At least one output column is required")
    pseudo_session = EphemeralPseudonymSession(set())
    out_headers: List[str] = []
    for i in keep_indices:
        alias = indexed.get(i, {}).get("header")
        h_val = headers[i] if alias is None else alias
        # Mask sensitive values embedded inside column header itself if present
        h_masked, _ = _mask_scalar_text_sync(
            h_val,
            policy_v2,
            OperatorSettings.from_legacy_mask_style(operator=default_operator),
            sensitivity,
            pseudo_session,
        )
        if neutralize_formulas:
            h_masked, _ = sanitize_spreadsheet_formula(h_masked)
        out_headers.append(h_masked)

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delim, lineterminator=line_terminator)
    writer.writerow(out_headers)

    preview_rows = []
    preview_changes = []
    rows_processed = 0
    masked_cells = 0
    formula_sanitized = 0
    matched_rule_ids: Set[str] = set()

    for r_idx, row in enumerate(reader):
        rows_processed += 1
        if len(row) != len(headers):
            raise ValueError("CSV row width differs from the header")
        out_row: List[str] = []
        changed = []

        for c_idx in keep_indices:
            h_name = headers[c_idx].strip()
            h_key = h_name.lower()
            cell_val = row[c_idx]
            plan = indexed.get(c_idx, {})
            col_op: OperatorName = plan.get("operator") or col_op_map.get(h_key, default_operator)
            op_cfg = OperatorSettings.from_legacy_mask_style(operator=col_op)

            if not cell_val.strip():
                out_row.append(cell_val)
                changed.append(False)
                continue

            if (plan.get("action") == "mask" or h_key in full_mask_set or (r_idx, c_idx) in cell_set
                    or col_op_map.get(h_key) not in (None, "", "keep", "auto_detect")):
                if col_op == "column_drop":
                    new_val = ""
                else:
                    new_val, _ = compute_operator_replacement(
                        cell_val,
                        h_name or "tabular_cell",
                        forbid_partial_or_reversible=True,
                        settings=op_cfg,
                        pseudo_session=pseudo_session,
                    )
                masked_cells += 1
            else:
                new_val, dets = _mask_scalar_text_sync(cell_val, policy_v2, op_cfg, sensitivity, pseudo_session)
                if dets:
                    masked_cells += 1
                    for det in dets:
                        matched_rule_ids.update(det.get("rule_ids") or [det["rule_id"]])

            if neutralize_formulas:
                new_val, was_san = sanitize_spreadsheet_formula(new_val)
                if was_san:
                    formula_sanitized += 1
            out_row.append(new_val)
            changed.append(new_val != cell_val)

        writer.writerow(out_row)
        if len(preview_rows) < 100:
            preview_rows.append(out_row)
            preview_changes.append(changed)

    masked_csv = buf.getvalue()
    ver = verify_masked_output(
        masked_csv,
        policy_v2,
        applied_operator=default_operator,
        dropped_columns=list(drop_columns),
        present_headers=out_headers,
    )
    return {
        "masked_text": masked_csv,
        "delimiter": delim,
        "headers": out_headers,
        "source_columns": keep_indices,
        "preview_rows": preview_rows,
        "preview_changes": preview_changes,
        "rows_processed": rows_processed,
        "masked_cell_count": masked_cells,
        "matched_rule_ids": sorted(matched_rule_ids),
        "formula_sanitized_count": formula_sanitized,
        "verification": ver,
    }


# ============================================================================
# Local File Inspect -> Plan -> Execute -> Verify Pipeline (Streaming)
# ============================================================================

def inspect_local_file(
    file_path: Path,
    policy_v2: PolicySpecV2,
    *,
    explicit_format: str = "auto",
    sample_bytes: int = 131_072,
) -> Dict[str, Any]:
    """Inspect file format, encoding, schema/headers, sensitive column candidates, and risks without loading huge files."""
    if not file_path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    file_size = file_path.stat().st_size
    with file_path.open("rb") as fh:
        head_bytes = fh.read(sample_bytes)

    encoding, has_bom = detect_file_encoding(head_bytes)
    sample_text = head_bytes.decode(encoding, errors="replace")
    fmt = detect_format_from_path_or_sample(file_path, sample_text, explicit_format)
    filename_risks = inspect_filename_sensitivity(file_path.name, policy_v2)

    schema_info: Dict[str, Any] = {}
    if fmt in ("csv", "tsv"):
        tab = inspect_tabular_text(sample_text, policy_v2, delimiter="\t" if fmt == "tsv" else ",", max_preview_rows=10)
        schema_info = {
            "headers": tab["headers"],
            "sampled_rows": tab["total_rows"],
            "columns": tab["columns"],
        }
    elif fmt in ("json", "jsonl"):
        keys_seen: Dict[str, List[str]] = {}
        for ln in sample_text.splitlines()[:30]:
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if isinstance(v, (str, int, float)):
                            keys_seen.setdefault(str(k), []).append(str(v))
            except Exception:
                break
        if not keys_seen and sample_text.lstrip().startswith(("{", "[")):
            try:
                parsed = json.loads(sample_text)
                items = parsed if isinstance(parsed, list) else [parsed]
                for it in items[:20]:
                    if isinstance(it, dict):
                        for k, v in it.items():
                            if isinstance(v, (str, int, float)):
                                keys_seen.setdefault(str(k), []).append(str(v))
            except Exception:
                pass
        schema_info = {
            "fields": [
                classify_column_sensitivity(k, vals, policy_v2)
                for k, vals in list(keys_seen.items())[:80]
            ]
        }

    # Quick sample detection counts by category (raw-text-free!)
    nv = normalize_for_detection(sample_text[:65_536])
    sample_hits = evaluate_policy_deterministic_rules(nv, policy_v2.rules)
    if policy_v2.enable_default_pii:
        sample_hits.extend(run_default_pii_recognizers(nv))
    cat_counts: Dict[str, int] = {}
    for h in sample_hits:
        cat_counts[h.category] = cat_counts.get(h.category, 0) + 1

    return {
        "stage": "inspect",
        "file_name_redacted": "[SENSITIVE_FILENAME]" if filename_risks else file_path.name,
        "filename_sensitive_categories": filename_risks,
        "byte_size": file_size,
        "encoding": encoding,
        "has_utf8_bom": has_bom,
        "detected_format": fmt,
        "sample_scanned_chars": len(sample_text[:65_536]),
        "sample_only_notice": "주의: 제한된 샘플 분석 결과입니다. 샘플 미탐지만으로 파일 전체의 안전성이 보장되지 않으므로 반드시 Execute 후 전체 Verify를 수행해야 합니다.",
        "sample_category_counts": cat_counts,
        "schema": schema_info,
        "policy_version": policy_v2.policy_version,
        "detector_version": DETECTOR_VERSION,
    }


def build_execution_plan(
    inspect_report: Dict[str, Any],
    policy_v2: PolicySpecV2,
    *,
    default_operator: str = "category_label",
    category_operators: Optional[Dict[str, str]] = None,
    drop_columns: Sequence[str] = (),
    column_operators: Optional[Dict[str, str]] = None,
    sensitivity: int = 65,
    neutralize_formulas: bool = True,
) -> Dict[str, Any]:
    """Create a deterministic, auditable local execution & verification plan (`Plan` stage)."""
    fmt = inspect_report["detected_format"]
    auto_col_ops: Dict[str, str] = dict(column_operators or {})
    for col in (inspect_report.get("schema") or {}).get("columns", []):
        cname = col["column_name"]
        if col.get("recommended_sensitive") and cname not in auto_col_ops and cname not in drop_columns:
            auto_col_ops[cname] = default_operator

    return {
        "stage": "plan",
        "plan_version": "1.0",
        "detected_format": fmt,
        "encoding": inspect_report["encoding"],
        "policy_version": policy_v2.policy_version,
        "detector_version": DETECTOR_VERSION,
        "rule_count": len(policy_v2.rules),
        "enable_default_pii": policy_v2.enable_default_pii,
        "sensitivity": sensitivity,
        "default_operator": default_operator,
        "category_operators": dict(category_operators or {}),
        "drop_columns": list(drop_columns),
        "column_operators": auto_col_ops,
        "neutralize_formulas": neutralize_formulas,
        "streaming_strategy": (
            "csv_row_streaming"
            if fmt in ("csv", "tsv")
            else ("jsonl_record_streaming" if fmt == "jsonl" else ("json_ast_traversal" if fmt == "json" else "overlapping_chunk_streaming"))
        ),
        "verification_plan": {
            "full_output_deterministic_rescan": True,
            "verify_dropped_columns_absent": bool(drop_columns),
            "block_release_on_residual_mandatory": True,
        },
    }


def _mask_json_node(
    node: Any,
    policy_v2: PolicySpecV2,
    op_cfg: OperatorSettings,
    sensitivity: int,
    drop_keys: Set[str],
    field_ops: Dict[str, str],
    pseudo_session: EphemeralPseudonymSession,
    stats: Dict[str, int],
) -> Any:
    if isinstance(node, dict):
        out: Dict[str, Any] = {}
        for k, v in node.items():
            k_str = str(k)
            if k_str.lower() in drop_keys:
                stats["dropped_fields"] = stats.get("dropped_fields", 0) + 1
                continue
            if isinstance(v, str) and k_str.lower() in field_ops:
                f_op = OperatorSettings.from_legacy_mask_style(operator=field_ops[k_str.lower()])
                rep, _ = compute_operator_replacement(
                    v,
                    k_str,
                    forbid_partial_or_reversible=True,
                    settings=f_op,
                    pseudo_session=pseudo_session,
                )
                stats["detections"] = stats.get("detections", 0) + 1
                out[k_str] = rep
            else:
                out[k_str] = _mask_json_node(v, policy_v2, op_cfg, sensitivity, drop_keys, field_ops, pseudo_session, stats)
        return out
    if isinstance(node, list):
        return [_mask_json_node(item, policy_v2, op_cfg, sensitivity, drop_keys, field_ops, pseudo_session, stats) for item in node]
    if isinstance(node, str) and node.strip():
        masked, dets = _mask_scalar_text_sync(node, policy_v2, op_cfg, sensitivity, pseudo_session)
        stats["detections"] = stats.get("detections", 0) + len(dets)
        return masked
    return node


def _json_array_values(source):
    """Decode one array element at a time from just after the opening bracket."""
    parts = []
    count = depth = 0
    quoted = escaped = expecting_value = False
    while chunk := source.read(STREAM_CHUNK_CHARS):
        start = 0
        for index, character in enumerate(chunk):
            if quoted:
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == '"':
                    quoted = False
                continue
            if character == '"':
                quoted = True
            elif character in "{[":
                depth += 1
            elif depth and character in "}]":
                depth -= 1
            elif depth == 0 and character in ",]":
                count += index - start
                if count > MAX_JSON_VALUE_CHARS:
                    raise ValueError("A JSON array value exceeds the supported size")
                parts.append(chunk[start:index])
                item = "".join(parts).strip(" \t\r\n")
                if item:
                    yield json.loads(item)
                elif character != "]" or expecting_value:
                    raise ValueError("JSON array element is missing")
                if character == "]":
                    if chunk[index + 1:].strip(" \t\r\n") or any(
                        tail.strip(" \t\r\n") for tail in iter(lambda: source.read(STREAM_CHUNK_CHARS), "")
                    ):
                        raise ValueError("Unexpected content after the JSON array")
                    return
                expecting_value = True
                parts.clear()
                count = 0
                start = index + 1
        parts.append(chunk[start:])
        count += len(chunk) - start
        if count > MAX_JSON_VALUE_CHARS:
            raise ValueError("A JSON array value exceeds the supported size")
    raise ValueError("JSON array is unfinished")


def _mask_json_document(source, destination, mask_value, cancel_check):
    while opening := source.read(1):
        if opening not in " \t\r\n":
            break
    if opening != "[":
        content = source.read(MAX_JSON_VALUE_CHARS + 1)
        if len(content) >= MAX_JSON_VALUE_CHARS:
            raise ValueError("Standalone JSON value exceeds the supported size")
        json.dump(mask_value(json.loads(opening + content)), destination, ensure_ascii=False, allow_nan=False)
        return 1
    destination.write("[")
    records = 0
    for value in _json_array_values(source):
        if cancel_check and cancel_check():
            raise InterruptedError("cancelled_by_caller")
        if records:
            destination.write(",")
        destination.write("\n")
        json.dump(mask_value(value), destination, ensure_ascii=False, allow_nan=False)
        records += 1
    destination.write("\n]" if records else "]")
    return records


def verify_local_file(
    path: Path,
    policy_v2: PolicySpecV2,
    *,
    applied_operator: str = "category_label",
    dropped_columns: Sequence[str] = (),
    present_headers: Sequence[str] = (),
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Verify overlapping windows of the full UTF-8 result using bounded memory."""
    if any(rule.type == "semantic" and rule.mandatory for rule in policy_v2.rules):
        raise ValueError("The offline runtime cannot verify a mandatory semantic rule")
    digest = hashlib.sha256()
    residual_count = 0
    categories, rule_ids, leaked_columns = set(), set(), set()
    if dropped_columns and not present_headers and path.suffix.lower() in {".csv", ".tsv"}:
        with path.open("r", encoding="utf-8", newline="") as table:
            delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
            present_headers = next(csv.reader(table, delimiter=delimiter, strict=True), [])
    carry = ""
    with path.open("r", encoding="utf-8", newline="") as source:
        while True:
            if cancel_check and cancel_check():
                raise InterruptedError("cancelled_by_caller")
            piece = source.read(STREAM_CHUNK_CHARS)
            window = carry + piece
            if not window:
                break
            digest.update(piece.encode("utf-8"))
            report = verify_masked_output(
                window, policy_v2, applied_operator=applied_operator,
                dropped_columns=dropped_columns, present_headers=present_headers,
            )
            residual_count += report["residual_detection_count"]
            categories.update(report["residual_categories"])
            rule_ids.update(report["residual_rule_ids"])
            leaked_columns.update(report["leaked_dropped_columns"])
            if not piece:
                break
            carry = window[-STREAM_OVERLAP_CHARS:]
    clean = residual_count == 0 and not leaked_columns
    return {
        "verified_clean": clean, "release_allowed_after_human_review": clean,
        "residual_detection_count": residual_count, "residual_categories": sorted(categories),
        "residual_rule_ids": sorted(rule_ids), "leaked_dropped_columns": sorted(leaked_columns),
        "output_sha256": digest.hexdigest(), "policy_version": policy_v2.policy_version,
    }


def execute_and_verify_local_file(
    input_path: Path,
    output_path: Path,
    policy_v2: PolicySpecV2,
    plan: Dict[str, Any],
    *,
    cancel_check: Optional[Callable[[], bool]] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> Dict[str, Any]:
    """Stream-process `input_path` into `output_path` via atomic temp file, then verify the ENTIRE output."""
    started = time.perf_counter()
    if input_path.resolve() == output_path.resolve() or output_path.exists() or output_path.is_symlink():
        raise ValueError("Use a new output path for masked files")
    if input_path.suffix.lower() in UNSUPPORTED_BINARY_CONTAINERS:
        raise ValueError("Direct masking is not supported for this binary format")
    if any(rule.type == "semantic" and rule.mandatory for rule in policy_v2.rules):
        raise ValueError("The offline runtime cannot verify a mandatory semantic rule")
    total_bytes = input_path.stat().st_size
    encoding = str(plan.get("encoding") or "utf-8")
    fmt = str(plan.get("detected_format") or "txt")
    sensitivity = int(plan.get("sensitivity", 65))
    default_op = str(plan.get("default_operator") or "category_label")
    cat_ops = plan.get("category_operators") or {}
    drop_cols = [str(c) for c in (plan.get("drop_columns") or [])]
    col_ops = {str(k).lower(): str(v) for k, v in (plan.get("column_operators") or {}).items()}
    neutralize_formulas = bool(plan.get("neutralize_formulas", True))

    op_cfg = OperatorSettings.from_legacy_mask_style(
        operator=default_op,
        category_operators=cat_ops,
    )
    pseudo_session = EphemeralPseudonymSession(set())

    input_hasher = hashlib.sha256()
    with input_path.open("rb") as b_fh:
        while True:
            b_chunk = b_fh.read(131_072)
            if not b_chunk:
                break
            input_hasher.update(b_chunk)
    input_sha256 = input_hasher.hexdigest()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tb_mask_", suffix=".tmp", dir=str(output_path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)

    records_processed = 0
    total_detections = 0
    formula_sanitized = 0
    out_headers: List[str] = []

    try:
        if fmt in ("csv", "tsv"):
            delim = "\t" if fmt == "tsv" else ","
            drop_set = {c.strip().lower() for c in drop_cols if c.strip()}
            with input_path.open("r", encoding=encoding, newline="") as r_fh, tmp_path.open(
                "w", encoding="utf-8", newline=""
            ) as w_fh:
                reader = csv.reader(r_fh, delimiter=delim, strict=True)
                writer = csv.writer(w_fh, delimiter=delim, lineterminator="\n")
                headers = next(reader, None)
                if headers is not None:
                    keep_idx = [i for i, h in enumerate(headers) if h.strip().lower() not in drop_set]
                    for i in keep_idx:
                        hm, hd = _mask_scalar_text_sync(headers[i], policy_v2, op_cfg, sensitivity, pseudo_session)
                        total_detections += len(hd)
                        if neutralize_formulas:
                            hm, ws = sanitize_spreadsheet_formula(hm)
                            if ws:
                                formula_sanitized += 1
                        out_headers.append(hm)
                    writer.writerow(out_headers)

                    for row in reader:
                        if cancel_check and cancel_check():
                            raise InterruptedError("cancelled_by_caller")
                        records_processed += 1
                        if len(row) != len(headers):
                            raise ValueError("CSV row width differs from the header")
                        padded = row
                        out_row: List[str] = []
                        for i in keep_idx:
                            h_key = headers[i].strip().lower()
                            val = padded[i]
                            if not val.strip():
                                out_row.append(val)
                                continue
                            if h_key in col_ops and col_ops[h_key] not in ("keep", "auto_detect"):
                                c_cfg = OperatorSettings.from_legacy_mask_style(operator=col_ops[h_key])
                                nv_str, _ = compute_operator_replacement(
                                    val,
                                    headers[i].strip() or "column",
                                    forbid_partial_or_reversible=True,
                                    settings=c_cfg,
                                    pseudo_session=pseudo_session,
                                )
                                total_detections += 1
                            else:
                                nv_str, dets = _mask_scalar_text_sync(val, policy_v2, op_cfg, sensitivity, pseudo_session)
                                total_detections += len(dets)
                            if neutralize_formulas:
                                nv_str, ws = sanitize_spreadsheet_formula(nv_str)
                                if ws:
                                    formula_sanitized += 1
                            out_row.append(nv_str)
                        writer.writerow(out_row)
                        if progress_callback and records_processed % 500 == 0:
                            progress_callback(min(total_bytes, records_processed * 80), total_bytes)

        elif fmt == "jsonl":
            drop_set = {c.strip().lower() for c in drop_cols if c.strip()}
            stats: Dict[str, int] = {"detections": 0}
            with input_path.open("r", encoding=encoding) as r_fh, tmp_path.open(
                "w", encoding="utf-8"
            ) as w_fh:
                for line in r_fh:
                    if cancel_check and cancel_check():
                        raise InterruptedError("cancelled_by_caller")
                    records_processed += 1
                    raw_ln = line.strip()
                    if not raw_ln:
                        w_fh.write("\n")
                        continue
                    try:
                        obj = json.loads(raw_ln)
                        masked_obj = _mask_json_node(
                            obj, policy_v2, op_cfg, sensitivity, drop_set, col_ops, pseudo_session, stats
                        )
                        w_fh.write(json.dumps(masked_obj, ensure_ascii=False, allow_nan=False) + "\n")
                    except json.JSONDecodeError:
                        raise ValueError("JSONL record is invalid") from None
            total_detections = stats["detections"]

        elif fmt == "json":
            drop_set = {c.strip().lower() for c in drop_cols if c.strip()}
            stats = {"detections": 0}
            def mask_json_value(value):
                return _mask_json_node(value, policy_v2, op_cfg, sensitivity, drop_set, col_ops, pseudo_session, stats)

            with input_path.open("r", encoding=encoding) as source, tmp_path.open("w", encoding="utf-8") as dest:
                records_processed = _mask_json_document(source, dest, mask_json_value, cancel_check)
            total_detections = stats["detections"]

        else:
            # Streaming overlapping chunk processor for TXT / LOG / Markdown / Code
            # Guarantees sensitive spans straddling chunk boundaries (including very long single-line log records)
            # are detected intact without loading multi-hundred-MB logs into memory!
            carry = ""
            bytes_seen = 0
            with input_path.open("r", encoding=encoding) as r_fh, tmp_path.open(
                "w", encoding="utf-8"
            ) as w_fh:
                while True:
                    if cancel_check and cancel_check():
                        raise InterruptedError("cancelled_by_caller")
                    piece = r_fh.read(STREAM_CHUNK_CHARS)
                    eof = piece == ""
                    window = carry + piece
                    if not window:
                        break
                    records_processed += 1

                    if eof:
                        safe_cut = len(window)
                    else:
                        # Prefer cutting at the last newline before `len(window) - STREAM_OVERLAP_CHARS`
                        target_cut = max(1, len(window) - STREAM_OVERLAP_CHARS)
                        nl_pos = window.rfind("\n", max(0, target_cut - 2048), target_cut + 512)
                        if nl_pos > 0:
                            safe_cut = nl_pos + 1
                        else:
                            # Very long single-line record without newline -> cut at whitespace near target_cut
                            ws_pos = window.rfind(" ", max(0, target_cut - 256), target_cut + 128)
                            safe_cut = (ws_pos + 1) if ws_pos > 0 else target_cut

                    # Detect on FULL `window` (which includes `STREAM_OVERLAP_CHARS` lookahead past `safe_cut`),
                    # and if a detected span straddles `safe_cut`, advance `safe_cut` past `span.end`!
                    nv = normalize_for_detection(window)
                    hits = evaluate_policy_deterministic_rules(nv, policy_v2.rules)
                    hits.extend(run_default_pii_recognizers(
                        nv, disabled_optional_ids=set(policy_v2.disabled_optional_pii_ids),
                        mandatory_only=not policy_v2.enable_default_pii,
                    ))
                    _, spans = fuse_and_resolve_spans(
                        window,
                        hits,
                        sensitivity=sensitivity,
                        operator_settings=op_cfg,
                        policy_version=policy_v2.policy_version,
                    )
                    for sp in spans:
                        if sp.start < safe_cut < sp.end:
                            safe_cut = sp.end

                    commit_slice = window[:safe_cut]
                    carry = window[safe_cut:]

                    commit_spans = [sp for sp in spans if sp.end <= safe_cut]
                    if commit_spans:
                        pieces: List[str] = []
                        cursor = 0
                        for sp in commit_spans:
                            if sp.start > cursor:
                                pieces.append(commit_slice[cursor : sp.start])
                            raw_sl = commit_slice[sp.start : sp.end]
                            rep, _ = compute_operator_replacement(
                                raw_sl,
                                sp.category,
                                forbid_partial_or_reversible=sp.forbid_partial_or_reversible,
                                settings=op_cfg,
                                pseudo_session=pseudo_session,
                            )
                            pieces.append(rep)
                            cursor = sp.end
                        if cursor < len(commit_slice):
                            pieces.append(commit_slice[cursor:])
                        masked_commit = "".join(pieces)
                    else:
                        masked_commit = commit_slice
                    total_detections += len(commit_spans)
                    w_fh.write(masked_commit)

                    bytes_seen += len(commit_slice.encode("utf-8"))
                    if progress_callback:
                        progress_callback(min(total_bytes, bytes_seen), total_bytes)
                    if eof and not carry:
                        break

        verify_started = time.perf_counter()
        verification = verify_local_file(
            tmp_path, policy_v2, applied_operator=default_op,
            dropped_columns=drop_cols, present_headers=out_headers, cancel_check=cancel_check,
        )
        if not verification["verified_clean"]:
            raise RuntimeError(
                f"verification_failed_residual_sensitive_data:{','.join(verification['residual_categories']) or 'columns'}"
            )
        verification_ms = round((time.perf_counter()-verify_started)*1000, 2)
        with input_path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != input_sha256:
                raise ValueError("Input changed during processing")

        if os.name == "nt":
            os.rename(tmp_path, output_path)
        else:
            os.link(tmp_path, output_path)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

        return {
            "stage": "completed_and_verified",
            "status": "completed",
            "verified_clean": True,
            "requires_review": True,
            "automated_release_allowed": False,
            "detected_format": fmt,
            "encoding_in": encoding,
            "encoding_out": "utf-8",
            "input_bytes": total_bytes,
            "output_bytes": output_path.stat().st_size,
            "input_sha256": input_sha256,
            "output_sha256": verification["output_sha256"],
            "records_processed": records_processed,
            "detection_count": total_detections,
            "formula_sanitized_count": formula_sanitized,
            "policy_version": policy_v2.policy_version,
            "detector_version": DETECTOR_VERSION,
            "elapsed_ms": elapsed_ms,
            "verification_ms": verification_ms,
        }
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
