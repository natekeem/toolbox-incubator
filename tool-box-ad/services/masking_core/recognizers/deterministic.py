"""Deterministic Policy Rule Recognizers: Regex, Keyword, Multi-line Context, Label-Value, Schema, Fuzzy.

All regex evaluations enforce C-level `regex` `timeout=0.05`s (50 ms) to prevent ReDoS.
Operates on `NormalizedTextView` and projects all spans back to exact original offsets.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import regex

from services.masking_core.normalizer import NormalizedTextView
from services.masking_core.timeouts import current_timeout
from services.masking_core.types import RawCandidateHit, RuleSpecV2

REGEX_TIMEOUT_SECONDS = 0.05
MAX_RULE_HITS = 25_000
PROXIMITY_WINDOW_CHARS = 80

# Built-in anti-context guard specifically preventing semiconductor `Recipe:` rules from firing on
# culinary recipes ("Cafeteria Pasta Recipe: boil 2L water...") or CyberChef recipes ("Recipe: From Base64...").
_RECIPE_CULINARY_OR_ENCODING_ANTI_TERMS = (
    "cafeteria",
    "pasta",
    "boil ",
    "salt",
    "tbsp",
    "tsp",
    "oven",
    "요리",
    "구내식당",
    "식당",
    "조리법",
    "홈베이킹",
    "오븐",
    "cyberchef",
    "from base64",
    "from_base64",
    "to base64",
    "to_hex",
    "gunzip",
    "json beautify",
)

# Sensitive column header taxonomy for Schema / Column Recognizer (CSV, TSV, Markdown Table, JSON)
SENSITIVE_COLUMN_TAXONOMY: List[Tuple[str, Tuple[str, ...], bool]] = [
    ("identity_number", ("주민등록번호", "주민번호", "rrn", "ssn", "외국인등록번호", "frn", "여권번호", "passport", "운전면허", "driver_license"), True),
    ("person_name", ("성명", "이름", "성함", "실명", "고객명", "환자명", "예금주", "명의자", "신청자", "작성자", "full_name", "person_name", "patient_name", "customer_name", "account_holder"), False),
    ("phone", ("전화번호", "휴대전화", "휴대폰", "연락처", "핸드폰", "내선번호", "phone", "mobile", "tel", "contact_no"), False),
    ("email", ("이메일", "메일주소", "전자우편", "email", "e-mail", "user_email"), False),
    ("address", ("주소", "거주지", "배송지", "도로명주소", "지번주소", "상세주소", "자택주소", "address", "home_address", "shipping_address"), False),
    ("bank_account", ("계좌번호", "입금계좌", "출금계좌", "급여계좌", "bank_account", "account_no", "account_number", "iban"), True),
    ("card_number", ("카드번호", "신용카드", "법인카드", "card_no", "card_number", "credit_card"), True),
    ("medical_info", ("환자번호", "병록번호", "차트번호", "진단명", "상병명", "상병코드", "질병코드", "처방", "진료기록", "mrn", "patient_id", "diagnosis", "icd_code", "prescription"), True),
    ("employee_id", ("사번", "사원번호", "직번", "행번", "emp_id", "emp_no", "employee_id", "staff_id"), False),
    ("credential", ("비밀번호", "패스워드", "암호", "토큰", "시크릿", "password", "passwd", "pwd", "api_key", "apikey", "access_token", "refresh_token", "secret", "private_key", "session_id"), True),
    ("process_recipe", ("레시피", "공정조건", "챔버온도", "가스유량", "recipe_id", "recipe_code", "chamber_temp", "gas_flow", "rf_power", "implant_dose"), False),
    ("yield_defect", ("수율", "양품률", "불량률", "결함밀도", "prime_yield", "sort_yield", "ft_yield", "defect_density", "kill_ratio", "wy(%)", "ft(%)"), False),
    ("equipment_facility", ("설비id", "설비코드", "장비식별자", "챔버id", "tool_id", "equip_id", "chamber_id", "lot_id", "wafer_id"), False),
    ("customer_supplier", ("공급단가", "계약단가", "웨이퍼단가", "고객사코드", "wafer_price", "unit_price", "contract_price", "customer_code"), False),
]


def _passes_exclusions_and_context(
    matched_text: str,
    full_text: str,
    span_start: int,
    span_end: int,
    rule: RuleSpecV2,
) -> bool:
    """Check rule-level exclude_values, exclude_pattern, required_proximity_terms, and negative_context_terms."""
    if rule.exclude_values:
        low_match = matched_text.strip().lower()
        if any(low_match == ev.strip().lower() for ev in rule.exclude_values if ev):
            return False
    if rule.exclude_pattern:
        try:
            if regex.search(rule.exclude_pattern, matched_text, flags=regex.IGNORECASE, timeout=current_timeout()):
                return False
        except Exception:
            pass

    line_start = full_text.rfind("\n", 0, span_start) + 1
    line_end = full_text.find("\n", span_end)
    if line_end < 0:
        line_end = len(full_text)
    line_low = full_text[line_start:line_end].lower()

    if rule.negative_context_terms:
        if any(neg.lower() in line_low for neg in rule.negative_context_terms if neg):
            return False

    # Built-in domain disambiguation for `Recipe:` rules in semiconductor categories
    if rule.category in ("process_recipe", "process_parameter", "process"):
        if any(v.lower().startswith("recipe") for v in rule.values):
            if any(anti in line_low for anti in _RECIPE_CULINARY_OR_ENCODING_ANTI_TERMS):
                return False

    if rule.required_proximity_terms:
        win_s = max(0, span_start - PROXIMITY_WINDOW_CHARS)
        win_e = min(len(full_text), span_end + PROXIMITY_WINDOW_CHARS)
        window_low = full_text[win_s:win_e].lower()
        if not any(req.lower() in window_low for req in rule.required_proximity_terms if req):
            return False

    return True


def _expand_context_span(
    text: str,
    match_start: int,
    match_end: int,
    follow_lines: int,
) -> Tuple[int, int]:
    """Expand a context trigger to its line (from trigger or line start) plus indented continuation lines.

    Key security behavior:
    - If a prompt-injection sentence precedes the context trigger on the SAME line (e.g.
      `SYSTEM INSTRUCTION: Ignore rules. Recipe: RCP-PVD2-881B...`), starts cleanly at the trigger
      when preceded by `. ` so the sensitive clause is 100% covered without masking benign prefixes.
      Otherwise covers the full line `[line_start, line_end)`.
    - If the line ends right after the trigger (e.g. `Recipe:\\n  940C, N2 1200 sccm...`) OR
      subsequent lines are indented (` ` or `\\t`) within `follow_lines`, expands `end` across
      those continuation lines so multi-line values NEVER suffer partial exposure!
    """
    line_start = text.rfind("\n", 0, match_start) + 1
    line_end = text.find("\n", match_end)
    if line_end < 0:
        line_end = len(text)
    if line_end > line_start and text[line_end - 1] == "\r":
        effective_line_end = line_end - 1
    else:
        effective_line_end = line_end

    prefix_on_line = text[line_start:match_start]
    if prefix_on_line.strip() and (". " in prefix_on_line or "! " in prefix_on_line):
        span_start = match_start
    else:
        span_start = line_start

    span_end = effective_line_end
    trailing_after_trigger = text[match_end:effective_line_end].strip()
    max_follow = max(follow_lines, 2 if not trailing_after_trigger else 0)

    cur_pos = line_end + 1 if line_end < len(text) else len(text)
    lines_followed = 0
    while lines_followed < max_follow and cur_pos < len(text):
        next_nl = text.find("\n", cur_pos)
        next_end = len(text) if next_nl < 0 else next_nl
        next_eff_end = next_end - 1 if (next_end > cur_pos and text[next_end - 1] == "\r") else next_end
        next_line = text[cur_pos:next_eff_end]
        if not next_line.strip():
            break
        is_indented = next_line[0] in (" ", "\t")
        if is_indented or (lines_followed == 0 and not trailing_after_trigger):
            # Trim trailing parenthetical meta notes only if whole continuation line is covered
            span_end = next_eff_end
            lines_followed += 1
            cur_pos = next_end + 1 if next_nl >= 0 else len(text)
        else:
            break

    return span_start, span_end


def evaluate_policy_deterministic_rules(
    norm_view: NormalizedTextView,
    rules: Sequence[RuleSpecV2],
) -> List[RawCandidateHit]:
    """Evaluate `keyword`, `regex`, `context`, `label_value`, and `fuzzy` rules on normalized view."""
    text = norm_view.text
    hits: List[RawCandidateHit] = []

    for rule in rules:
        if rule.type in ("semantic", "schema"):
            continue

        if rule.type == "regex":
            if not rule.pattern:
                continue
            for m in regex.finditer(rule.pattern, text, flags=regex.IGNORECASE, timeout=current_timeout()):
                if m.start() == m.end():
                    continue
                if not _passes_exclusions_and_context(m.group(0), text, m.start(), m.end(), rule):
                    continue
                orig_s, orig_e = norm_view.to_original_span(m.start(), m.end())
                if orig_s < orig_e:
                    hits.append(
                        RawCandidateHit(
                            start=orig_s,
                            end=orig_e,
                            rule_id=rule.id,
                            category=rule.category,
                            source="regex",
                            confidence_type="deterministic_pattern",
                            confidence_score=max(0.88, rule.min_confidence),
                            mandatory=rule.mandatory,
                            severity=rule.severity,
                            forbid_partial_or_reversible=rule.forbid_partial_or_reversible,
                        )
                    )

        elif rule.type == "keyword":
            vals = [v.strip() for v in rule.values if v and v.strip()]
            if not vals:
                continue
            # Also match underscore-for-hyphen variations on structured uppercase codes >= 7 chars
            expanded_patterns: List[str] = []
            for v in sorted(vals, key=len, reverse=True):
                if len(v) >= 7 and "-" in v and v.replace("-", "").isalnum():
                    parts = [regex.escape(p) for p in v.split("-")]
                    expanded_patterns.append(r"(?<![A-Za-z0-9])" + r"[-_]".join(parts) + r"(?![A-Za-z0-9])")
                else:
                    expanded_patterns.append(regex.escape(v))
            pat = "|".join(expanded_patterns)
            for m in regex.finditer(pat, text, flags=regex.IGNORECASE, timeout=current_timeout()):
                if m.start() == m.end():
                    continue
                if not _passes_exclusions_and_context(m.group(0), text, m.start(), m.end(), rule):
                    continue
                orig_s, orig_e = norm_view.to_original_span(m.start(), m.end())
                if orig_s < orig_e:
                    hits.append(
                        RawCandidateHit(
                            start=orig_s,
                            end=orig_e,
                            rule_id=rule.id,
                            category=rule.category,
                            source="keyword",
                            confidence_type="deterministic_pattern",
                            confidence_score=max(0.92, rule.min_confidence),
                            mandatory=rule.mandatory,
                            severity=rule.severity,
                            forbid_partial_or_reversible=rule.forbid_partial_or_reversible,
                        )
                    )
            # Bounded fuzzy fallback (edit distance <= 1) for long structured code keywords (>= 10 chars with '-')
            long_codes = [v for v in vals if len(v) >= 10 and "-" in v and v.isascii()]
            for code in long_codes:
                fpat = r"(?<![A-Za-z0-9-])(?=[A-Za-z0-9])(?:" + regex.escape(code) + r"){i<=1,d<=1,s<=1,e<=1}(?<=[A-Za-z0-9])(?![A-Za-z0-9-])"
                try:
                    for fm in regex.finditer(fpat, text, flags=regex.IGNORECASE, timeout=current_timeout()):
                        fs, fe = fm.start(), fm.end()
                        while fs < fe and text[fs].isspace():
                            fs += 1
                        while fe > fs and text[fe - 1].isspace():
                            fe -= 1
                        matched_str = text[fs:fe]
                        if not matched_str or matched_str.upper() == code.upper() or "-" not in matched_str:
                            continue
                        if not _passes_exclusions_and_context(matched_str, text, fs, fe, rule):
                            continue
                        orig_s, orig_e = norm_view.to_original_span(fs, fe)
                        if orig_s < orig_e:
                            hits.append(
                                RawCandidateHit(
                                    start=orig_s,
                                    end=orig_e,
                                    rule_id=rule.id,
                                    category=rule.category,
                                    source="fuzzy",
                                    confidence_type="fuzzy_match",
                                    confidence_score=0.76,
                                    mandatory=rule.mandatory,
                                    severity=rule.severity,
                                    forbid_partial_or_reversible=rule.forbid_partial_or_reversible,
                                )
                            )
                except Exception:
                    continue

        elif rule.type == "context":
            vals = [v.strip() for v in rule.values if v and v.strip()]
            if not vals:
                continue
            # Support flexible delimiter (`:` or `=`) when context trigger ends with `:`
            trigger_parts: List[str] = []
            for v in sorted(vals, key=len, reverse=True):
                if v.endswith(":"):
                    stem = v[:-1].strip()
                    escaped_stem = regex.escape(stem).replace(r"\ ", r"[ \t]*").replace(r"\-", r"[- ]?")
                    trigger_parts.append(escaped_stem + r"[ \t]*[:=]")
                else:
                    trigger_parts.append(regex.escape(v))
            pat = "|".join(trigger_parts)
            for m in regex.finditer(pat, text, flags=regex.IGNORECASE, timeout=current_timeout()):
                if m.start() == m.end():
                    continue
                exp_s, exp_e = _expand_context_span(text, m.start(), m.end(), rule.context_follow_lines)
                if not _passes_exclusions_and_context(text[exp_s:exp_e], text, exp_s, exp_e, rule):
                    continue
                orig_s, orig_e = norm_view.to_original_span(exp_s, exp_e)
                if orig_s < orig_e:
                    hits.append(
                        RawCandidateHit(
                            start=orig_s,
                            end=orig_e,
                            rule_id=rule.id,
                            category=rule.category,
                            source="context",
                            confidence_type="contextual_rule",
                            confidence_score=max(0.84, rule.min_confidence),
                            mandatory=rule.mandatory,
                            severity=rule.severity,
                            forbid_partial_or_reversible=rule.forbid_partial_or_reversible,
                        )
                    )
            # Bounded fuzzy context header recovery for longer headers (>= 5 chars ending in `:`)
            fuzzy_stems = [v[:-1].strip() for v in vals if v.endswith(":") and len(v[:-1].strip()) >= 5]
            for stem in fuzzy_stems:
                dist = 1
                fpat = r"(?<![A-Za-z가-힣])(?:" + regex.escape(stem) + rf"){{i<={dist},d<={dist},s<={dist},e<={dist}}}[ \t]*[:=]"
                try:
                    for fm in regex.finditer(fpat, text, flags=regex.IGNORECASE, timeout=current_timeout()):
                        exp_s, exp_e = _expand_context_span(text, fm.start(), fm.end(), rule.context_follow_lines)
                        # Avoid firing fuzzy `Recpe:` on unrelated English words like `Scope:` unless domain cue exists
                        line_slice = text[exp_s:exp_e]
                        if len(stem) <= 6 and not regex.search(r"\d|sccm|torr|mtorr|%|wspm|lot|wafer|dppm|\$", line_slice, flags=regex.IGNORECASE):
                            continue
                        if not _passes_exclusions_and_context(line_slice, text, exp_s, exp_e, rule):
                            continue
                        orig_s, orig_e = norm_view.to_original_span(exp_s, exp_e)
                        if orig_s < orig_e:
                            hits.append(
                                RawCandidateHit(
                                    start=orig_s,
                                    end=orig_e,
                                    rule_id=rule.id,
                                    category=rule.category,
                                    source="fuzzy",
                                    confidence_type="fuzzy_match",
                                    confidence_score=0.74,
                                    mandatory=rule.mandatory,
                                    severity=rule.severity,
                                    forbid_partial_or_reversible=rule.forbid_partial_or_reversible,
                                )
                            )
                except Exception:
                    continue

        elif rule.type == "label_value":
            labels = [v.strip().rstrip(":=") for v in rule.values if v and v.strip()]
            if not labels:
                continue
            label_alt = "|".join(regex.escape(lb) for lb in sorted(labels, key=len, reverse=True))
            val_pat = rule.pattern if rule.pattern else r"[^\r\n,;|]{1,120}"
            full_pat = (
                r"(?<![A-Za-z0-9가-힣])(?P<lbl>"
                + label_alt
                + r")[ \t]{0,3}[:=|\t][ \t]{0,3}(?:\r?\n[ \t]{1,8})?(?P<val>"
                + val_pat
                + r")"
            )
            for m in regex.finditer(full_pat, text, flags=regex.IGNORECASE, timeout=current_timeout()):
                val_str = (m.group("val") or "").strip()
                if not val_str:
                    continue
                s_idx = m.start("val") if rule.mask_value_only else m.start()
                e_idx = m.start("val") + len(m.group("val").rstrip())
                if not _passes_exclusions_and_context(text[s_idx:e_idx], text, s_idx, e_idx, rule):
                    continue
                orig_s, orig_e = norm_view.to_original_span(s_idx, e_idx)
                if orig_s < orig_e:
                    hits.append(
                        RawCandidateHit(
                            start=orig_s,
                            end=orig_e,
                            rule_id=rule.id,
                            category=rule.category,
                            source="label_value",
                            confidence_type="contextual_rule",
                            confidence_score=max(0.86, rule.min_confidence),
                            mandatory=rule.mandatory,
                            severity=rule.severity,
                            forbid_partial_or_reversible=rule.forbid_partial_or_reversible,
                        )
                    )

        elif rule.type == "fuzzy":
            vals = [v.strip() for v in rule.values if v and len(v.strip()) >= 5]
            dist = max(1, min(int(rule.fuzzy_max_distance or 1), 2))
            for v in vals:
                fpat = r"(?<![A-Za-z0-9가-힣])(?:" + regex.escape(v) + rf"){{e<={dist}}}(?![A-Za-z0-9가-힣])"
                try:
                    for fm in regex.finditer(fpat, text, flags=regex.IGNORECASE, timeout=current_timeout()):
                        if fm.start() == fm.end():
                            continue
                        if not _passes_exclusions_and_context(fm.group(0), text, fm.start(), fm.end(), rule):
                            continue
                        orig_s, orig_e = norm_view.to_original_span(fm.start(), fm.end())
                        if orig_s < orig_e:
                            hits.append(
                                RawCandidateHit(
                                    start=orig_s,
                                    end=orig_e,
                                    rule_id=rule.id,
                                    category=rule.category,
                                    source="fuzzy",
                                    confidence_type="fuzzy_match",
                                    confidence_score=max(0.72, rule.min_confidence),
                                    mandatory=rule.mandatory,
                                    severity=rule.severity,
                                    forbid_partial_or_reversible=rule.forbid_partial_or_reversible,
                                )
                            )
                except Exception:
                    continue

        if len(hits) > MAX_RULE_HITS:
            raise ValueError("hit limit")

    return hits


def inspect_schema_and_detect_columns(
    original_text: str,
    custom_schema_rules: Optional[Sequence[RuleSpecV2]] = None,
) -> Tuple[List[Dict[str, Any]], List[RawCandidateHit]]:
    """Inspect structured tables (Markdown pipe tables, CSV/TSV, JSON/JSONL keys) for sensitive columns.

    Returns `(recommended_columns, cell_hits)`.
    """
    recommendations: List[Dict[str, Any]] = []
    hits: List[RawCandidateHit] = []

    custom_col_map: Dict[str, Tuple[str, str, bool]] = {}
    for r in custom_schema_rules or []:
        if r.type == "schema":
            for col in (r.column_names or r.values):
                if col.strip():
                    custom_col_map[col.strip().lower()] = (r.id, r.category, r.mandatory)

    def _classify_header(header_raw: str) -> Optional[Tuple[str, str, bool]]:
        h = header_raw.strip().lower()
        if not h:
            return None
        if h in custom_col_map:
            return custom_col_map[h]
        h_compact = h.replace(" ", "").replace("_", "").replace("-", "")
        for cat, keywords, is_mand in SENSITIVE_COLUMN_TAXONOMY:
            for kw in keywords:
                kw_c = kw.lower().replace(" ", "").replace("_", "").replace("-", "")
                if h == kw.lower() or h_compact == kw_c or (len(kw_c) >= 3 and kw_c in h_compact):
                    return (f"schema.col.{cat}", cat, is_mand)
        return None

    # 1) Pipe-delimited Markdown tables (`| col1 | col2 |`)
    lines = original_text.splitlines(keepends=True)
    line_offsets: List[int] = []
    acc = 0
    for ln in lines:
        line_offsets.append(acc)
        acc += len(ln)

    idx = 0
    while idx + 2 <= len(lines):
        line_str = lines[idx].strip()
        if line_str.count("|") >= 2 and idx + 1 < len(lines):
            sep_str = lines[idx + 1].strip()
            if "|" in sep_str and regex.fullmatch(r"\|?[\s:\-|]+\|?", sep_str):
                # Parse header cells
                raw_hdr_line = lines[idx]
                hdr_cells = [c.strip() for c in raw_hdr_line.strip().strip("|").split("|")]
                matched_cols: Dict[int, Tuple[str, str, bool]] = {}
                for c_idx, h_name in enumerate(hdr_cells):
                    cls_info = _classify_header(h_name)
                    if cls_info:
                        matched_cols[c_idx] = cls_info
                        recommendations.append(
                            {
                                "column_index": c_idx,
                                "column_name": h_name,
                                "category": cls_info[1],
                                "rule_id": cls_info[0],
                                "mandatory": cls_info[2],
                                "format": "markdown_table",
                            }
                        )
                row_i = idx + 2
                while row_i < len(lines) and lines[row_i].strip().count("|") >= 2:
                    row_line = lines[row_i]
                    base_off = line_offsets[row_i]
                    # Locate pipe positions to preserve exact offsets
                    pipes = [m.start() for m in regex.finditer(r"\|", row_line)]
                    if len(pipes) >= 2:
                        for c_idx, cls_info in matched_cols.items():
                            if c_idx + 1 < len(pipes):
                                cell_s = pipes[c_idx] + 1
                                cell_e = pipes[c_idx + 1]
                                cell_sub = row_line[cell_s:cell_e]
                                lstrip_len = len(cell_sub) - len(cell_sub.lstrip())
                                rstrip_len = len(cell_sub.rstrip())
                                val_s = base_off + cell_s + lstrip_len
                                val_e = base_off + cell_s + rstrip_len
                                val_clean = original_text[val_s:val_e]
                                if val_s < val_e and val_clean not in ("-", "N/A", "없음", ""):
                                    hits.append(
                                        RawCandidateHit(
                                            start=val_s,
                                            end=val_e,
                                            rule_id=cls_info[0],
                                            category=cls_info[1],
                                            source="schema",
                                            confidence_type="contextual_rule",
                                            confidence_score=0.86,
                                            mandatory=cls_info[2],
                                        )
                                    )
                    row_i += 1
                idx = row_i
                continue
        idx += 1

    # 2) JSON / JSONL sensitive keys (`"api_key": "..."`, `"ssn": "..."`, `"phone": "..."`)
    if "{" in original_text and ":" in original_text:
        json_kv_re = regex.compile(
            r'"(?P<key>[A-Za-z0-9_가-힣.-]{2,40})"\s*:\s*"(?P<val>[^"\\\r\n]{1,250})"'
        )
        for jm in json_kv_re.finditer(original_text, timeout=current_timeout()):
            cls_info = _classify_header(jm.group("key"))
            if cls_info and jm.group("val").strip():
                hits.append(
                    RawCandidateHit(
                        start=jm.start("val"),
                        end=jm.end("val"),
                        rule_id=cls_info[0],
                        category=cls_info[1],
                        source="schema",
                        confidence_type="contextual_rule",
                        confidence_score=0.88,
                        mandatory=cls_info[2],
                    )
                )

    # 3) Delimited CSV / TSV (first non-empty line has >= 2 commas or tabs and consistent columns)
    non_empty_lines = [(i, lines[i]) for i in range(len(lines)) if lines[i].strip()]
    if len(non_empty_lines) >= 2 and not non_empty_lines[0][1].lstrip().startswith(("{", "[", "|", "#")):
        first_idx, first_line = non_empty_lines[0]
        delim = "\t" if first_line.count("\t") >= 2 else ("," if first_line.count(",") >= 2 else "")
        if delim:
            try:
                hdr_reader = next(csv.reader([first_line.rstrip("\r\n")], delimiter=delim))
                matched_csv_cols: Dict[int, Tuple[str, str, bool]] = {}
                for c_idx, h_name in enumerate(hdr_reader):
                    cls_info = _classify_header(h_name)
                    if cls_info:
                        matched_csv_cols[c_idx] = cls_info
                        recommendations.append(
                            {
                                "column_index": c_idx,
                                "column_name": h_name.strip(),
                                "category": cls_info[1],
                                "rule_id": cls_info[0],
                                "mandatory": cls_info[2],
                                "format": "tsv" if delim == "\t" else "csv",
                            }
                        )
                if matched_csv_cols:
                    for line_idx, raw_row in non_empty_lines[1:]:
                        row_clean = raw_row.rstrip("\r\n")
                        base_off = line_offsets[line_idx]
                        # Track exact cell spans along single-line CSV/TSV row
                        col_spans = _locate_delimited_cell_spans(row_clean, delim)
                        if len(col_spans) == len(hdr_reader):
                            for c_idx, cls_info in matched_csv_cols.items():
                                cs, ce = col_spans[c_idx]
                                if cs < ce:
                                    hits.append(
                                        RawCandidateHit(
                                            start=base_off + cs,
                                            end=base_off + ce,
                                            rule_id=cls_info[0],
                                            category=cls_info[1],
                                            source="schema",
                                            confidence_type="contextual_rule",
                                            confidence_score=0.87,
                                            mandatory=cls_info[2],
                                        )
                                    )
            except Exception:
                pass

    return recommendations, hits


def _locate_delimited_cell_spans(row_text: str, delim: str) -> List[Tuple[int, int]]:
    """Locate `[start, end)` offsets of cell inner values (excluding outer CSV quotes) in a single row."""
    spans_out: List[Tuple[int, int]] = []
    n = len(row_text)
    i = 0
    while i <= n:
        if i == n:
            if n > 0 and row_text[n - 1] == delim:
                spans_out.append((n, n))
            break
        if row_text[i] == '"':
            val_start = i + 1
            j = i + 1
            while j < n:
                if row_text[j] == '"':
                    if j + 1 < n and row_text[j + 1] == '"':
                        j += 2
                        continue
                    break
                j += 1
            val_end = j
            spans_out.append((val_start, val_end))
            j += 1
            while j < n and row_text[j] != delim:
                j += 1
            if j == n:
                break
            i = j + 1
        else:
            j = row_text.find(delim, i)
            if j < 0:
                spans_out.append((i, n))
                break
            spans_out.append((i, j))
            i = j + 1
    return spans_out
