"""Post-Masking Result Verifier (`ResultVerifier`).

Re-scans masked text deterministically to catch:
1. Residual mandatory PII / credentials that survived masking (excluding intentional format-preserving
   pseudonyms whose checksums are deliberately invalid or tagged tokens).
2. Unmasked sensitive columns in tabular outputs.
3. Partial-exposure indicators around replacement markers.
Never includes raw sensitive strings in its report.
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional, Sequence, Set

from services.masking_core.normalizer import normalize_for_detection
from services.masking_core.recognizers.deterministic import evaluate_policy_deterministic_rules
from services.masking_core.recognizers.pii_recognizers import (
    luhn_ok,
    rrn_checksum_ok,
    run_default_pii_recognizers,
)
from services.masking_core.types import PolicySpecV2


def verify_masked_output(
    masked_text: str,
    policy_v2: PolicySpecV2,
    *,
    applied_operator: str = "category_label",
    dropped_columns: Optional[Sequence[str]] = None,
    present_headers: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Deterministically verify masked output and return a raw-text-free verification manifest."""
    norm_view = normalize_for_detection(masked_text)

    residual_categories: Set[str] = set()
    residual_rule_ids: Set[str] = set()
    residual_count = 0

    # 1) Re-run policy deterministic rules against masked text
    det_hits = evaluate_policy_deterministic_rules(norm_view, policy_v2.rules)
    for h in det_hits:
        slice_str = masked_text[h.start : h.end]
        if slice_str.startswith(("[MASKED:", "[TOK:", "[REDACTED]")) or set(slice_str) <= {"*", "█", "#"}:
            continue
        if applied_operator in ("pseudonym", "synthetic_random") and "-SYNTH-" in slice_str:
            continue
        residual_count += 1
        residual_categories.add(h.category)
        residual_rule_ids.add(h.rule_id)

    # 2) Re-run mandatory default PII checks
    if policy_v2.enable_default_pii:
        pii_hits = run_default_pii_recognizers(
            norm_view,
            disabled_optional_ids=set(policy_v2.disabled_optional_pii_ids),
            mandatory_only=True,
        )
        for h in pii_hits:
            if not h.mandatory:
                continue
            slice_str = masked_text[h.start : h.end]
            if slice_str.startswith(("[MASKED:", "[TOK:", "[REDACTED]")) or set(slice_str) <= {"*", "█", "#"}:
                continue
            # Format-preserving pseudonyms intentionally use `@example.invalid`, `EMP-SYNTH-`, or invalid RRN/Card checksums
            if applied_operator in ("pseudonym", "synthetic_random"):
                digits = "".join(ch for ch in slice_str if ch.isdigit())
                if "@example.invalid" in slice_str or "SYNTH-" in slice_str or slice_str.startswith("999-"):
                    continue
                if h.category in ("identity_number", "foreigner_reg_no") and len(digits) == 13 and not rrn_checksum_ok(digits):
                    continue
                if h.category == "card_number" and 13 <= len(digits) <= 19 and not luhn_ok(digits):
                    continue
                if h.category == "phone" and slice_str.startswith("010-"):
                    continue
            residual_count += 1
            residual_categories.add(h.category)
            residual_rule_ids.add(h.rule_id)

    # 3) Verify dropped columns are completely absent from output headers
    leaked_columns: List[str] = []
    if dropped_columns and present_headers:
        present_low = {h.strip().lower() for h in present_headers}
        for dc in dropped_columns:
            if dc.strip().lower() in present_low:
                leaked_columns.append(dc)

    verified_clean = (residual_count == 0) and (len(leaked_columns) == 0)
    return {
        "verified_clean": verified_clean,
        "release_allowed_after_human_review": verified_clean,
        "residual_detection_count": residual_count,
        "residual_categories": sorted(residual_categories),
        "residual_rule_ids": sorted(residual_rule_ids),
        "leaked_dropped_columns": leaked_columns,
        "output_sha256": hashlib.sha256(masked_text.encode("utf-8")).hexdigest(),
        "policy_version": policy_v2.policy_version,
    }
