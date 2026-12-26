"""Translate explicit OCR-edit feedback into minimized Shared Learning events."""
from services.learning_recipe_service import FEEDBACK_RULE_IDS, submit_feedback

EVENTS = {
    "missed": "false_negative", "false_positive": "false_positive",
    "resized": "span_boundary_error", "added": "false_negative",
    "deleted": "false_positive", "recategorized": "wrong_category",
    "repeated_miss": "repeated_miss", "repeated_value": "repeated_miss",
    "layout": "span_boundary_error", "ocr_error": "span_boundary_error",
}
PATTERNS = {
    "reference_code": "[UPPER:3]-[DIGIT:4]",
    "account": "[DIGIT:3]-[DIGIT:3]-[DIGIT:4]",
}
CATEGORIES = {
    "person_name", "account_number", "identity_number", "phone", "address", "email",
    "patient_id", "diagnosis", "disease_code", "qr_code", "barcode", "custom_sensitive",
}


def record_image_feedback(user, event, claims):
    pattern = PATTERNS.get(event.get("pattern"), "")
    proposal = bool(pattern and event["event"] in {"missed", "added", "repeated_miss"})
    return submit_feedback({
        "feedback_type": EVENTS[event["event"]],
        "category": event["category"] if event.get("category") in CATEGORIES else "custom_sensitive",
        "policy_id": event.get("policy_id") or "",
        "detector_engine": "image-layout",
        "related_rule_id": next((rid for rid in event.get("rule_ids") or [] if rid in FEEDBACK_RULE_IDS), ""),
        "minimized_context": {"grid_cell": event["grid_cell"]} if event.get("grid_cell") is not None else {},
        "scope": "personal",
        "generalized_shape": pattern if proposal else "",
        "auto_generate_candidate": proposal,
        "explicit_consent": False,
    }, user, policy_digest=claims["version"])
