"""Use the shared engine without exposing OCR text in the service response."""
from services.masking_core.engine import SharedMaskingEngine, build_default_semantic_provider
from services.masking_core.ocr_bridge import join_ocr_blocks, project_ocr_detections
from services.masking_core.types import PolicySpecV2


async def analyze_image_blocks(blocks, size, policy, settings):
    pol = PolicySpecV2.from_any(policy)
    if settings.mode == "legacy":
        mode = "ai_precision" if pol.enable_text_llm else "balanced"
    else:
        mode = {"fast": "fast", "balanced": "balanced", "semantic": "ai_precision"}[settings.mode]
    sensitivity = {"low": 85, "normal": pol.sensitivity, "high": 35}[settings.sensitivity]
    rows = [{"block_id": str(block.id), "text": block.text, "bbox": block.bbox} for block in blocks]
    text, ranges = join_ocr_blocks(rows)
    needs_semantic = mode == "ai_precision" or any(rule.type == "semantic" and rule.mandatory for rule in pol.rules)
    engine = SharedMaskingEngine(llm_provider=build_default_semantic_provider() if needs_semantic else None)
    result = await engine.analyze(text, pol, mode=mode, sensitivity=sensitivity, include_masked_text=False)
    projected = project_ocr_detections(result["detections"], ranges, *size, padding=0)
    return projected, result["warnings"]
