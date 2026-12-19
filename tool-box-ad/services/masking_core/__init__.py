"""Shared Masking Core public API (HTTP/DB/UI independent)."""
from services.masking_core.compiler import (
    build_policy_bundle,
    compile_policy_v2_to_v1_dict,
    detect_policy_conflicts,
    diff_policies,
    verify_policy_bundle_integrity,
)
from services.masking_core.engine import (
    SharedMaskingEngine,
    build_default_semantic_provider,
    get_configured_max_web_chars,
)
from services.masking_core.normalizer import NormalizedTextView, normalize_for_detection
from services.masking_core.ocr_bridge import map_ocr_blocks_to_regions
from services.masking_core.operators import KOREAN_CATEGORY_LABELS, compute_operator_replacement
from services.masking_core.providers import inspect_runtime_engine_capabilities
from services.masking_core.recognizers.pii_recognizers import (
    DEFAULT_PII_CATALOG,
    MANDATORY_PII_RULE_IDS,
    run_default_pii_recognizers,
)
from services.masking_core.span_resolver import fuse_and_resolve_spans, sensitivity_to_confidence_floor
from services.masking_core.types import (
    DETECTOR_VERSION,
    DetectionMode,
    DetectionSpan,
    OperatorName,
    OperatorSettings,
    PolicySpecV2,
    RawCandidateHit,
    RuleSpecV2,
    build_utf16_offset_table,
)
from services.masking_core.verifier import verify_masked_output

__all__ = [
    "DEFAULT_PII_CATALOG",
    "DETECTOR_VERSION",
    "KOREAN_CATEGORY_LABELS",
    "MANDATORY_PII_RULE_IDS",
    "DetectionMode",
    "DetectionSpan",
    "NormalizedTextView",
    "OperatorName",
    "OperatorSettings",
    "PolicySpecV2",
    "RawCandidateHit",
    "RuleSpecV2",
    "SharedMaskingEngine",
    "build_default_semantic_provider",
    "build_policy_bundle",
    "build_utf16_offset_table",
    "compile_policy_v2_to_v1_dict",
    "compute_operator_replacement",
    "detect_policy_conflicts",
    "diff_policies",
    "fuse_and_resolve_spans",
    "get_configured_max_web_chars",
    "inspect_runtime_engine_capabilities",
    "map_ocr_blocks_to_regions",
    "normalize_for_detection",
    "run_default_pii_recognizers",
    "sensitivity_to_confidence_floor",
    "verify_masked_output",
    "verify_policy_bundle_integrity",
]
