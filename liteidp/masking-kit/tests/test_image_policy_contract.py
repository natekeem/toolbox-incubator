import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.models.image_masking import Policy, Selections
from app.services.image_masking import MaskingEngine
from app.services.masking_providers import OpenAICompatibleProvider
from test_masking import OCR, raw


def test_frozen_schema_and_rule_validation():
    schema = Path(__file__).resolve().parents[1] / "contracts/policy.schema.json"
    assert Policy.model_json_schema() == json.loads(schema.read_text(encoding="utf-8"))
    for rule in [{"type": "regex", "pattern": "("}, {"type": "context", "values": [" "]},
                 {"type": "semantic", "instruction": " "}]:
        with pytest.raises(ValidationError):
            Policy.model_validate({"rules": [{"id": "test", "category": "fixture", **rule}]})


def test_invalid_semantic_output_remains_partial():
    class Malformed:
        async def classify(self, *_):
            return Selections.model_validate({"detections": [{"block_id": True, "rule_id": "builtin.person"}]}).detections

    result = asyncio.run(MaskingEngine(OCR(), Malformed()).run(raw(), Policy(), include_image=False))
    assert result["status"] == "partial"
    assert "text_llm_failed" in result["warnings"]
    assert result["requires_review"] is True


def test_unencrypted_nonlocal_provider_rejected():
    with pytest.raises(ValueError):
        OpenAICompatibleProvider("http://example.invalid/v1", "", "fixture")
