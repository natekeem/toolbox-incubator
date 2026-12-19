"""7-Mode Rule Builder & Deterministic Example-Based Pattern Induction Service (Section 12).

Allows non-Regex users to construct, test, ReDoS-verify, and conflict-check rules via:
1. Specific words / strings (`keyword`)
2. Positive & negative example-based pattern induction (`infer_rule_candidates`)
3. Text span selection with surrounding context cue extraction (`selection`)
4. Table column header + sample cell induction (`column`)
5. Label & multi-line context conditions (`label_value` / `context`)
6. Natural-language Semantic rule (`semantic`)
7. Direct Regex input (`regex`)

Never auto-executes or auto-saves LLM-generated patterns without deterministic sandbox verification + user approval.
"""
from __future__ import annotations

import re
import time
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple

import regex

from services.masking_core.compiler import _compile_rule_v2_to_v1_dict, detect_policy_conflicts
from services.masking_core.normalizer import normalize_for_detection
from services.masking_core.recognizers.deterministic import evaluate_policy_deterministic_rules
from services.masking_core.types import RuleSpecV2

REDOS_ADVERSARIAL_PROBES: Tuple[str, ...] = (
    ("a" * 180) + "!" + ("a" * 180),
    ("A1-" * 120) + "?",
    ("0" * 200) + "X",
    ("가" * 180) + ":",
    (" " * 200) + "END",
)


def generalize_token_shape(value: str) -> str:
    """Convert a concrete sensitive token into a privacy-safe abstract structural signature.

    Example: `EMP-2026-0412` -> `[UPPER:3]-[DIGIT:4]-[DIGIT:4]`
    Never preserves actual characters or digits of the sensitive value.
    """
    s = value.strip()
    if not s:
        return "[EMPTY]"
    tokens: List[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if "A" <= ch <= "Z":
            kind = "UPPER"
            pred = lambda c: "A" <= c <= "Z"
        elif "a" <= ch <= "z":
            kind = "LOWER"
            pred = lambda c: "a" <= c <= "z"
        elif ch.isdigit():
            kind = "DIGIT"
            pred = lambda c: c.isdigit()
        elif "가" <= ch <= "힣":
            kind = "KO"
            pred = lambda c: "가" <= c <= "힣"
        elif ch in "-_./:@| ":
            tokens.append(ch if ch in "-_./:@" else " ")
            i += 1
            continue
        else:
            kind = "SYM"
            pred = lambda c: not (c.isalnum() or "가" <= c <= "힣" or c in "-_./:@| ")

        j = i + 1
        while j < n and pred(s[j]):
            j += 1
        tokens.append(f"[{kind}:{j - i}]")
        i = j
    return "".join(tokens)[:240]


def _segment_token_for_regex(val: str) -> List[Tuple[str, str]]:
    """Decompose a sample string into `(kind, substring)` chunks for deterministic regex induction."""
    out: List[Tuple[str, str]] = []
    i = 0
    n = len(val)
    while i < n:
        ch = val[i]
        if ch.isascii() and ch.isupper():
            k, pred = "UPPER", lambda c: c.isascii() and c.isupper()
        elif ch.isascii() and ch.islower():
            k, pred = "LOWER", lambda c: c.isascii() and c.islower()
        elif ch.isdigit():
            k, pred = "DIGIT", lambda c: c.isdigit()
        elif "가" <= ch <= "힣":
            k, pred = "KO", lambda c: "가" <= c <= "힣"
        elif ch in "-_./:@":
            out.append(("DELIM", ch))
            i += 1
            continue
        elif ch.isspace():
            j = i + 1
            while j < n and val[j].isspace():
                j += 1
            out.append(("SPACE", " "))
            i = j
            continue
        else:
            out.append(("LIT", ch))
            i += 1
            continue
        j = i + 1
        while j < n and pred(val[j]):
            j += 1
        out.append((k, val[i:j]))
        i = j
    return out


def induce_deterministic_regex(positives: Sequence[str], negatives: Sequence[str] = ()) -> str:
    """Deterministically infer a safe, bounded regex pattern from 1+ positive examples (zero nested quantifiers)."""
    cleaned = [p.strip() for p in positives if p and p.strip()]
    if not cleaned:
        return ""

    segmented = [_segment_token_for_regex(p) for p in cleaned]
    first_len = len(segmented[0])

    # Case 1: Aligned token structure across all positive examples (e.g. `WFR-LOT-7721`, `WFR-LOT-8840`)
    if all(len(seg) == first_len for seg in segmented):
        regex_parts: List[str] = []
        for col_idx in range(first_len):
            col_items = [seg[col_idx] for seg in segmented]
            kinds = {k for k, _ in col_items}
            texts = [t for _, t in col_items]
            min_l = min(len(t) for t in texts)
            max_l = max(len(t) for t in texts)
            qty = f"{{{min_l}}}" if min_l == max_l else f"{{{min_l},{max_l}}}"

            # Keep shared alphabetic prefix literal when identical across >=2 examples or uppercase tag followed by delimiter
            if len(set(texts)) == 1 and col_items[0][0] in ("DELIM", "LIT"):
                if texts[0] in ("-", "_"):
                    regex_parts.append("[-_]")
                else:
                    regex_parts.append(regex.escape(texts[0]))
            elif (
                col_idx == 0
                and len(set(t.upper() for t in texts)) == 1
                and col_items[0][0] == "UPPER"
                and first_len >= 3
                and segmented[0][1][0] == "DELIM"
            ):
                regex_parts.append(regex.escape(texts[0].upper()))
            elif kinds == {"DIGIT"}:
                regex_parts.append(rf"\d{qty}")
            elif kinds == {"UPPER"}:
                regex_parts.append(rf"[A-Z]{qty}")
            elif kinds == {"LOWER"}:
                regex_parts.append(rf"[a-z]{qty}")
            elif kinds <= {"UPPER", "LOWER"}:
                regex_parts.append(rf"[A-Za-z]{qty}")
            elif kinds <= {"UPPER", "LOWER", "DIGIT"}:
                regex_parts.append(rf"[A-Za-z0-9]{qty}")
            elif kinds == {"KO"}:
                regex_parts.append(rf"[가-힣]{qty}")
            elif kinds == {"DELIM"}:
                delims = "".join(sorted({regex.escape(t) for t in texts}))
                regex_parts.append(f"[{delims}]")
            elif kinds == {"SPACE"}:
                regex_parts.append(r"[ \t]{1,3}")
            else:
                regex_parts.append(rf"[^\s,;]{qty}")

        body = "".join(regex_parts)
    else:
        # Case 2: Heterogeneous shapes -> Check shared prefix before delimiter or general bounded character class
        common_prefix = ""
        first_up = cleaned[0]
        for idx_ch, ch in enumerate(first_up):
            if all(len(x) > idx_ch and x[idx_ch].upper() == ch.upper() for x in cleaned):
                common_prefix += ch
            else:
                break
        min_rem = max(1, min(len(x) - len(common_prefix) for x in cleaned))
        max_rem = max(1, max(len(x) - len(common_prefix) for x in cleaned))
        if len(common_prefix) >= 2 and any(c.isalnum() for c in common_prefix):
            body = regex.escape(common_prefix) + rf"[A-Za-z0-9가-힣._-]{{{min_rem},{max_rem}}}"
        else:
            min_total = min(len(x) for x in cleaned)
            max_total = max(len(x) for x in cleaned)
            if all(x.isascii() for x in cleaned):
                body = rf"[A-Za-z0-9._-]{{{min_total},{max_total}}}"
            else:
                body = rf"[A-Za-z0-9가-힣._-]{{{min_total},{max_total}}}"

    # Add clean non-alphanumeric boundaries when starts/ends with word/Korean chars
    if cleaned[0][0].isalnum() or "가" <= cleaned[0][0] <= "힣":
        body = r"(?<![A-Za-z0-9가-힣])" + body
    if cleaned[0][-1].isalnum() or "가" <= cleaned[0][-1] <= "힣":
        body = body + r"(?![A-Za-z0-9가-힣])"

    # If induced regex accidentally matches a provided negative example, fall back to stricter alternation/prefix
    if negatives:
        try:
            comp = regex.compile(body, flags=regex.IGNORECASE)
            if any(comp.search(neg.strip(), timeout=0.03) for neg in negatives if neg and neg.strip()):
                strict_alt = "|".join(regex.escape(p) for p in sorted(set(cleaned), key=len, reverse=True)[:30])
                body = rf"(?<![A-Za-z0-9가-힣])(?:{strict_alt})(?![A-Za-z0-9가-힣])"
        except Exception:
            pass

    return body[:512]


def extract_prefix_label_cue(sample_text: str, sel_start: int, sel_end: int) -> Optional[str]:
    """Extract an immediately preceding label cue (`Label:` / `라벨 =`) before `[sel_start, sel_end)` if present."""
    if not sample_text or not (0 <= sel_start < sel_end <= len(sample_text)):
        return None
    left_window = sample_text[max(0, sel_start - 36) : sel_start]
    m = regex.search(r"([A-Za-z가-힣][A-Za-z0-9가-힣 _/-]{0,22})[ \t]{0,3}[:=|][ \t]{0,4}\Z", left_window)
    if m:
        return m.group(1).strip()
    return None


def infer_rule_candidates(
    *,
    category: str,
    positive_examples: Sequence[str] = (),
    negative_examples: Sequence[str] = (),
    sample_text: str = "",
    selection_start: Optional[int] = None,
    selection_end: Optional[int] = None,
    column_name: str = "",
    column_values: Sequence[str] = (),
    existing_rules: Sequence[RuleSpecV2] = (),
) -> Dict[str, Any]:
    """Generate and auto-test 6 candidate rule types (`keyword`, `regex`, `context`, `label_value`, `schema`, `semantic`)."""
    cat = re.sub(r"[^a-zA-Z0-9_.-]+", "_", (category or "custom_sensitive").strip()) or "custom_sensitive"
    short_uid = uuid.uuid4().hex[:6]

    positives: List[str] = [p.strip() for p in positive_examples if p and p.strip()]
    negatives: List[str] = [n.strip() for n in negative_examples if n and n.strip()]

    detected_label: Optional[str] = None
    if sample_text and selection_start is not None and selection_end is not None:
        if 0 <= selection_start < selection_end <= len(sample_text):
            sel_val = sample_text[selection_start:selection_end].strip()
            if sel_val and sel_val not in positives:
                positives.insert(0, sel_val)
            detected_label = extract_prefix_label_cue(sample_text, selection_start, selection_end)

    for cv in column_values:
        if cv and cv.strip() and cv.strip() not in positives and len(positives) < 25:
            positives.append(cv.strip())

    candidates_raw: List[Tuple[str, str, RuleSpecV2]] = []

    # 1) Regex Candidate (Deterministic pattern induction — primary)
    if positives:
        rx_pat = induce_deterministic_regex(positives, negatives)
        if rx_pat:
            candidates_raw.append(
                (
                    "예시 기반 정규식 (Regex 패턴 추론)",
                    "긍정/부정 예시의 문자 클래스·길이·구분자를 결정론적으로 일반화한 정규식입니다.",
                    RuleSpecV2(
                        id=f"custom.{cat}.rx.{short_uid}",
                        type="regex",
                        category=cat,
                        pattern=rx_pat,
                        positive_examples=positives[:5],
                        negative_examples=negatives[:5],
                    ),
                )
            )

    # 2) Keyword Dictionary Candidate
    if positives:
        uniq_pos = list(dict.fromkeys(positives))[:50]
        candidates_raw.append(
            (
                "특정 단어·문자열 사전 (Keyword)",
                "입력된 예시 문자열과 정확히 일치하는 항목만 오탐 없이 탐지합니다.",
                RuleSpecV2(
                    id=f"custom.{cat}.kw.{short_uid}",
                    type="keyword",
                    category=cat,
                    values=uniq_pos,
                ),
            )
        )

    # 3) Label-Value Candidate
    lbl_candidates = [detected_label] if detected_label else ([column_name.strip()] if column_name.strip() else [])
    if lbl_candidates:
        val_rx = induce_deterministic_regex(positives, negatives) if positives else r"[^\r\n,;|]{1,80}"
        # Strip outer lookarounds when embedding inside label_value
        val_rx_clean = val_rx.replace("(?<![A-Za-z0-9가-힣])", "").replace("(?![A-Za-z0-9가-힣])", "")
        candidates_raw.append(
            (
                "라벨-값 조건 규칙 (Label-Value)",
                f"'{lbl_candidates[0]}:' 라벨 뒤에 위치하는 값을 문맥 기반으로 정밀 탐지합니다.",
                RuleSpecV2(
                    id=f"custom.{cat}.lbl.{short_uid}",
                    type="label_value",
                    category=cat,
                    values=lbl_candidates,
                    pattern=val_rx_clean[:256],
                    mask_value_only=True,
                ),
            )
        )

    # 4) Multi-line Context Candidate
    ctx_triggers = [f"{detected_label}:"] if detected_label else (
        [f"{column_name.strip()}:"] if column_name.strip() else ([f"{positives[0].split(':')[0].strip()}:"] if positives and ":" in positives[0] else [])
    )
    if ctx_triggers:
        candidates_raw.append(
            (
                "다중 줄 문맥 조건 (Context)",
                "헤더 문구가 포함된 줄과 들여쓰기된 연속 줄 전체를 안전하게 보호합니다.",
                RuleSpecV2(
                    id=f"custom.{cat}.ctx.{short_uid}",
                    type="context",
                    category=cat,
                    values=ctx_triggers,
                    context_follow_lines=2,
                ),
            )
        )

    # 5) Schema / Column Rule Candidate
    if column_name.strip() or detected_label:
        col_target = column_name.strip() or (detected_label or "")
        candidates_raw.append(
            (
                "표·JSON 컬럼 스키마 규칙 (Schema Rule)",
                f"CSV/TSV/마크다운 표/JSON에서 '{col_target}' 컬럼(필드)의 모든 셀 값을 탐지합니다.",
                RuleSpecV2(
                    id=f"custom.{cat}.col.{short_uid}",
                    type="schema",
                    category=cat,
                    column_names=[col_target],
                    values=[col_target],
                ),
            )
        )

    # 6) Natural-language Semantic Rule Candidate
    sem_desc = (
        f"Select confidential or sensitive values belonging to category '{cat}'"
        + (f" associated with '{detected_label or column_name}'" if (detected_label or column_name) else "")
        + "; ignore generic explanations, field headers, or public definitions."
    )
    candidates_raw.append(
        (
            "자연어 AI 문맥 규칙 (Semantic Rule)",
            "정형 패턴 없이 자연어 회의록·이메일에 서술된 민감 문맥을 AI 정밀 모드에서 보조 탐지합니다.",
            RuleSpecV2(
                id=f"custom.{cat}.sem.{short_uid}",
                type="semantic",
                category=cat,
                instruction=sem_desc,
                positive_examples=positives[:5],
                negative_examples=negatives[:5],
            ),
        )
    )

    evaluated_candidates: List[Dict[str, Any]] = []
    for title, explanation, rule_v2 in candidates_raw:
        report = test_rule_candidate(
            rule_v2,
            positive_examples=positives,
            negative_examples=negatives,
            preview_text=sample_text,
            existing_rules=existing_rules,
        )
        evaluated_candidates.append(
            {
                "title": title,
                "explanation": explanation,
                "rule_v2": rule_v2.to_v2_dict(),
                "rule_v1": _compile_rule_v2_to_v1_dict(rule_v2),
                "evaluation": report,
            }
        )

    return {
        "inferred_shape": generalize_token_shape(positives[0]) if positives else "",
        "detected_prefix_label": detected_label,
        "candidate_count": len(evaluated_candidates),
        "candidates": evaluated_candidates,
    }


def test_rule_candidate(
    rule: RuleSpecV2,
    *,
    positive_examples: Sequence[str] = (),
    negative_examples: Sequence[str] = (),
    preview_text: str = "",
    existing_rules: Sequence[RuleSpecV2] = (),
) -> Dict[str, Any]:
    """Run deterministic sandbox testing: positive recall, negative FP check, runtime, ReDoS probe, and conflict check."""
    t0 = time.perf_counter()
    redos_safe = True
    redos_detail = "ok"

    # 1) Compile & adversarial ReDoS safety check (50 ms C-level timeout)
    if rule.type in ("regex", "label_value") and rule.pattern:
        try:
            comp = regex.compile(rule.pattern, flags=regex.IGNORECASE)
            for probe in REDOS_ADVERSARIAL_PROBES:
                comp.search(probe, timeout=0.05)
        except TimeoutError:
            redos_safe = False
            redos_detail = "redos_timeout_exceeded_50ms"
        except Exception as exc:
            redos_safe = False
            redos_detail = f"invalid_regex:{exc}"

    pos_results: List[Dict[str, Any]] = []
    pos_matched = 0
    for idx, sample in enumerate(positive_examples):
        s_clean = sample.strip()
        if not s_clean:
            continue
        matched = False
        if redos_safe and rule.type not in ("semantic", "schema"):
            try:
                nv = normalize_for_detection(s_clean)
                hits = evaluate_policy_deterministic_rules(nv, [rule])
                matched = len(hits) > 0
            except TimeoutError:
                redos_safe = False
                redos_detail = "redos_timeout_on_positive_sample"
        elif rule.type == "schema":
            matched = True
        if matched:
            pos_matched += 1
        pos_results.append({"index": idx, "matched": matched, "missed": not matched})

    neg_results: List[Dict[str, Any]] = []
    neg_fp_count = 0
    for idx, sample in enumerate(negative_examples):
        s_clean = sample.strip()
        if not s_clean:
            continue
        matched = False
        if redos_safe and rule.type not in ("semantic", "schema"):
            try:
                nv = normalize_for_detection(s_clean)
                hits = evaluate_policy_deterministic_rules(nv, [rule])
                matched = len(hits) > 0
            except TimeoutError:
                redos_safe = False
                redos_detail = "redos_timeout_on_negative_sample"
        if matched:
            neg_fp_count += 1
        neg_results.append({"index": idx, "false_positive": matched})

    preview_spans: List[Dict[str, int]] = []
    if preview_text and redos_safe and rule.type not in ("semantic", "schema"):
        try:
            nv = normalize_for_detection(preview_text[:50_000])
            p_hits = evaluate_policy_deterministic_rules(nv, [rule])
            preview_spans = [{"start": h.start, "end": h.end} for h in p_hits[:200]]
        except TimeoutError:
            redos_safe = False
            redos_detail = "redos_timeout_on_preview_text"

    conflicts = detect_policy_conflicts(list(existing_rules) + [rule])
    rule_conflicts = [c for c in conflicts if c.get("rule_id") == rule.id or c.get("other_rule_id") == rule.id]
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    total_pos = len(pos_results)
    total_neg = len(neg_results)
    ready_for_approval = (
        redos_safe
        and not any(c["severity"] == "error" for c in rule_conflicts)
        and (rule.type in ("semantic", "schema") or total_pos == 0 or pos_matched > 0)
        and neg_fp_count == 0
    )

    return {
        "redos_safe": redos_safe,
        "redos_status": redos_detail,
        "elapsed_ms": elapsed_ms,
        "positive_total": total_pos,
        "positive_matched": pos_matched,
        "false_negative_count": max(0, total_pos - pos_matched),
        "negative_total": total_neg,
        "false_positive_count": neg_fp_count,
        "positive_results": pos_results,
        "negative_results": neg_results,
        "preview_hit_count": len(preview_spans),
        "preview_spans": preview_spans,
        "conflicts": rule_conflicts,
        "ready_for_approval": ready_for_approval,
    }
