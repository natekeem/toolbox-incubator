"""OCR Span -> Pixel Bounding Box Reverse-Mapping Bridge for Image Masking / Codex Integration.

Conforms to `contracts/ocr_span_mapping.v1.schema.json` (`pixel_xyxy_exclusive` coordinates).
Joins OCR blocks with newline separators so cross-block context (e.g., `사번:` on block 1 and value on
indented block 2) is preserved, then projects every detected character span back onto one or more
pixel bounding boxes `[x1, y1, x2, y2]` clamped to `[0..image_width, 0..image_height]`.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.masking_core.normalizer import normalize_for_detection
from services.masking_core.recognizers.deterministic import evaluate_policy_deterministic_rules
from services.masking_core.recognizers.pii_recognizers import run_default_pii_recognizers
from services.masking_core.span_resolver import fuse_and_resolve_spans
from services.masking_core.types import PolicySpecV2


def _clamp_bbox(bbox: Sequence[int], width: int, height: int, pad: int) -> Tuple[int, int, int, int]:
    x1 = max(0, min(width - 1, int(bbox[0]) - pad))
    y1 = max(0, min(height - 1, int(bbox[1]) - pad))
    x2 = max(x1 + 1, min(width, int(bbox[2]) + pad))
    y2 = max(y1 + 1, min(height, int(bbox[3]) + pad))
    return (x1, y1, x2, y2)


def _subspan_bbox(
    block: Dict[str, Any],
    local_start: int,
    local_end: int,
    width: int,
    height: int,
    pad: int,
) -> Tuple[int, int, int, int]:
    txt = str(block.get("text") or "")
    n = max(1, len(txt))
    bx1, by1, bx2, by2 = [int(v) for v in block["bbox"]]
    char_boxes = block.get("char_boxes")

    if isinstance(char_boxes, list) and len(char_boxes) == len(txt) and 0 <= local_start < local_end <= len(txt):
        sub_boxes = char_boxes[local_start:local_end]
        sx1 = min(int(b[0]) for b in sub_boxes)
        sy1 = min(int(b[1]) for b in sub_boxes)
        sx2 = max(int(b[2]) for b in sub_boxes)
        sy2 = max(int(b[3]) for b in sub_boxes)
        return _clamp_bbox((sx1, sy1, sx2, sy2), width, height, pad)

    # Proportional horizontal interpolation across block width
    bw = max(1, bx2 - bx1)
    rx1 = bx1 + int(math.floor((local_start / n) * bw))
    rx2 = bx1 + int(math.ceil((local_end / n) * bw))
    if rx2 <= rx1:
        rx2 = min(width, rx1 + 1)
    return _clamp_bbox((rx1, by1, rx2, by2), width, height, pad)


def map_ocr_blocks_to_regions(
    ocr_blocks: Sequence[Dict[str, Any]],
    *,
    image_width: int,
    image_height: int,
    policy_v2: Optional[PolicySpecV2] = None,
    padding_px: Optional[int] = None,
    sensitivity: Optional[int] = None,
) -> Dict[str, Any]:
    """Run deterministic Shared Masking Core over OCR blocks and map spans to `pixel_xyxy_exclusive` regions."""
    pol = policy_v2 or PolicySpecV2()
    pad = pol.padding_px if padding_px is None else max(0, min(50, int(padding_px)))
    sens = pol.sensitivity if sensitivity is None else int(sensitivity)

    if not ocr_blocks or image_width <= 0 or image_height <= 0:
        return {"coordinate_system": "pixel_xyxy_exclusive", "regions": []}

    joined_parts: List[str] = []
    block_ranges: List[Tuple[int, int, Dict[str, Any]]] = []
    cursor = 0
    for blk in ocr_blocks:
        b_txt = str(blk.get("text") or "")
        b_start = cursor
        b_end = cursor + len(b_txt)
        block_ranges.append((b_start, b_end, blk))
        joined_parts.append(b_txt)
        cursor = b_end + 1  # '\n'

    full_text = "\n".join(joined_parts)
    norm_view = normalize_for_detection(full_text)

    raw_hits = evaluate_policy_deterministic_rules(norm_view, pol.rules)
    if pol.enable_default_pii:
        raw_hits.extend(
            run_default_pii_recognizers(
                norm_view,
                disabled_optional_ids=set(pol.disabled_optional_pii_ids),
            )
        )

    _, resolved_spans = fuse_and_resolve_spans(
        full_text,
        raw_hits,
        sensitivity=sens,
        policy_version=pol.policy_version,
    )

    regions: List[Dict[str, Any]] = []
    reg_seq = 0
    for sp in resolved_spans:
        for b_start, b_end, blk in block_ranges:
            ov_s = max(sp.start, b_start)
            ov_e = min(sp.end, b_end)
            if ov_s >= ov_e:
                continue
            local_s = ov_s - b_start
            local_e = ov_e - b_start
            x1, y1, x2, y2 = _subspan_bbox(blk, local_s, local_e, image_width, image_height, pad)
            reg_seq += 1
            blk_id = str(blk.get("block_id") or f"blk-{reg_seq}")
            regions.append(
                {
                    "id": f"reg-{reg_seq}",
                    "detection_id": sp.detection_id,
                    "category": sp.category,
                    "bbox": [x1, y1, x2, y2],
                    "block_ids": [blk_id],
                    "block_local_spans": [
                        {
                            "block_id": blk_id,
                            "codepoint_start": local_s,
                            "codepoint_end": local_e,
                        }
                    ],
                    "sources": list(sp.sources),
                    "rule_ids": list(sp.rule_ids),
                    "confidence_type": sp.confidence_type,
                    "confidence_score": sp.confidence_score,
                    "mandatory": sp.mandatory,
                }
            )

    return {
        "coordinate_system": "pixel_xyxy_exclusive",
        "regions": regions,
    }
