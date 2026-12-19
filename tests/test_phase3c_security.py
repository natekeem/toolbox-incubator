"""RC regressions for fail-closed policy and output behavior using synthetic fixtures."""
import asyncio
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from test_phase3_features import client
from core.db import execute_query
from services.large_file_runtime import execute_and_verify_local_file
from services.learning_recipe_service import purge_expired_examples
from services.masking_core.compiler import build_policy_bundle, compile_policy_v2_to_v1_dict, verify_policy_bundle_integrity
from services.masking_core.engine import SharedMaskingEngine
from services.masking_core.types import PolicySpecV2, RuleSpecV2


def test_mandatory_default_remains_active_if_optional_detection_is_off():
    output = asyncio.run(SharedMaskingEngine().analyze(
        "Synthetic contact qa@example.test", PolicySpecV2(enable_default_pii=False),
        mode="fast", sensitivity=100,
    ))
    assert any(d.get("category") == "email" and d["mandatory"] for d in output["detections"])
    assert "qa@example.test" not in output["masked_text"]


def test_mandatory_semantic_is_partial_when_no_provider_in_fast_mode():
    policy = PolicySpecV2(rules=[RuleSpecV2(id="test.semantic", type="semantic", category="fixture",
                                          instruction="Classify the approved synthetic fixture.", mandatory=True)])
    output = asyncio.run(SharedMaskingEngine().analyze("Synthetic test content", policy, mode="fast"))
    assert output["status"] == "partial" and "text_llm_unavailable" in output["warnings"]


def test_policy_fails_if_budget_cannot_hold_rules():
    rules = [RuleSpecV2(id=f"test.{i}", type="keyword", category=f"fixture_{i}",
                        values=[f"synthetic label {i}"], mandatory=i % 2 == 0) for i in range(51)]
    assert len(compile_policy_v2_to_v1_dict(PolicySpecV2(rules=rules[:50]))["rules"]) == 50
    with pytest.raises(ValueError):
        compile_policy_v2_to_v1_dict(PolicySpecV2(rules=rules))


def test_approved_bundle_requires_the_trusted_public_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    authority = Ed25519PrivateKey.generate()
    bundle = build_policy_bundle(PolicySpecV2(), bundle_id="rc-test", sources=["builtin"],
                                 private_key=authority, subject="user1")
    public = authority.public_key()
    assert verify_policy_bundle_integrity(bundle, public_key=public, require_signature=True) == (True, "ok")
    assert verify_policy_bundle_integrity(
        bundle, public_key=public, require_signature=True, expected_subject="user2",
    ) == (False, "bundle_subject_mismatch")
    assert verify_policy_bundle_integrity(
        bundle, public_key=public, require_signature=True, expected_issuer="different",
    ) == (False, "bundle_issuer_mismatch")
    assert not verify_policy_bundle_integrity(bundle, require_signature=True)[0]
    assert not verify_policy_bundle_integrity({**bundle, "sources": ["different"]}, public_key=public,
                                               require_signature=True)[0]
    local = build_policy_bundle(PolicySpecV2(), bundle_id="rc-local", sources=[])
    assert not verify_policy_bundle_integrity(local, public_key=public, require_signature=True)[0]

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(timezone.utc) + timedelta(hours=25)

    with patch("services.masking_core.compiler.datetime", Later):
        assert verify_policy_bundle_integrity(bundle, public_key=public, require_signature=True) == (False, "bundle_expired")


def test_bundle_issuance_and_managed_agent_fail_closed(client, tmp_path, monkeypatch):
    monkeypatch.delenv("MASKING_BUNDLE_SIGNING_KEY", raising=False)
    client.post("/api/auth/dev-login", json={"user_id": "user1"})
    assert client.post("/api/masking-policies/bundle", json={}).status_code == 503
    cli = Path(__file__).resolve().parents[1] / "tool-box-ad/skills/text-masking/mask_text.py"
    source, destination = tmp_path / "source.txt", tmp_path / "masked.txt"
    source.write_text("synthetic fixture", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(cli), "mask", str(source), str(destination), "--reviewed", "--allow-unsigned-local"],
        env={**os.environ, "MASKING_AGENT_REQUIRE_APPROVED_BUNDLE": "1"}, capture_output=True,
    )
    assert proc.returncode == 2
    assert b"requires an approved policy bundle" in proc.stderr
    assert not destination.exists()


def test_production_does_not_offer_development_login(client, monkeypatch):
    monkeypatch.setenv("TOOLBOX_ENV", "production")
    monkeypatch.setenv("TOOLBOX_DEV_AUTH", "1")
    assert client.get("/api/health").json()["dev_auth"] is False
    assert client.post("/api/auth/dev-login", json={"user_id": "user1"}).status_code == 403


def test_feedback_consent_and_expiry(client, monkeypatch):
    monkeypatch.setenv("MASKING_FEEDBACK_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    assert client.post("/api/auth/dev-login", json={"user_id": "user1"}).status_code == 200
    marker = "private-synthetic@example.test"
    fields = {"feedback_type":"false_negative", "category":"email", "ephemeral_token":marker,
              "minimized_context":{"prefix_label":marker,"column_header":marker}, "auto_generate_candidate":False,
              "generalized_shape":marker, "related_rule_id":marker,
              "policy_version":marker, "detector_engine":marker}
    for consent in (False, True):
        response = client.post("/api/masking-policies/learning/feedback", json={**fields, "explicit_consent":consent})
        assert response.status_code == 201
        payload = response.json()["data"]
        row, = execute_query("SELECT * FROM toolbox_masking_feedback WHERE id = ?", (payload["id"],))
        assert marker not in json.dumps(row)
        if consent:
            assert row["encrypted_example_blob"].startswith("aesgcm1:")
        else:
            assert row["encrypted_example_blob"] is None
    proposal = client.post("/api/masking-policies/learning/feedback", json={
        **fields, "proposed_rule": {"id": "fixture", "type": "keyword", "values": [marker]},
    })
    assert proposal.status_code == 422
    purge_expired_examples("2099-01-01T00:00:00Z")
    assert execute_query("SELECT encrypted_example_blob FROM toolbox_masking_feedback WHERE id = ?",
                         (payload["id"],))[0]["encrypted_example_blob"] is None
    delete_url = "/api/masking-policies/learning/feedback/" + payload["id"]
    client.post("/api/auth/dev-login", json={"user_id": "user2"})
    assert client.delete(delete_url).status_code == 404
    client.post("/api/auth/dev-login", json={"user_id": "user1"})
    assert client.delete(delete_url).status_code == 204
    assert not execute_query("SELECT id FROM toolbox_masking_feedback WHERE id = ?", (payload["id"],))


def test_local_runtime_protects_existing_output_and_original(tmp_path):
    source, output = tmp_path/"source.txt", tmp_path/"current.txt"
    source.write_text("Synthetic contact qa@example.test", encoding="utf-8")
    output.write_text("Reviewed output", encoding="utf-8")
    for destination in (source, output):
        with pytest.raises(ValueError):
            execute_and_verify_local_file(source, destination, PolicySpecV2(), {"detected_format":"txt"})
    assert "qa@example.test" in source.read_text(encoding="utf-8")
    assert output.read_text(encoding="utf-8") == "Reviewed output"


def test_text_export_is_bound_to_required_spans_user_and_policy(client):
    client.post("/api/auth/dev-login", json={"user_id": "admin"})
    policy = client.post("/api/masking-policies", json={
        "scope": "corporate_mandatory", "title": "Synthetic mandatory field",
        "rules_v2": [{"id": "fixture.mandatory", "type": "keyword", "category": "reference",
                      "values": ["SYNTH-REF-4821"]}],
    }).json()["data"]
    client.post("/api/auth/dev-login", json={"user_id": "user1"})
    analysis = {"text": "🚀 SYNTH-REF-4821", "detection_mode": "fast",
                "enable_default_pii": False, "sensitivity": 0, "operator": "partial_mask"}
    preview = client.post("/api/text-masking/mask", json=analysis).json()["data"]
    required, = [hit for hit in preview["detections"] if hit["mandatory"]]
    assert required["applied_operator"] != "partial_mask"
    edit = {key: required[key] for key in ("utf16_start", "utf16_end", "replacement")}
    request = {"analysis": analysis, "checked": True, "review_receipt": preview["review_receipt"], "edits": [edit]}
    url = "/api/text-masking/export"
    saved = client.post(url, json=request)
    assert saved.status_code == 200
    assert saved.headers["Cache-Control"] == "no-store"
    assert saved.json()["data"]["masked_text"] == preview["masked_text"]
    assert client.post(url, json={**request, "checked": False}).status_code == 422
    assert client.post(url, json={**request, "edits": []}).status_code == 422
    assert client.post(url, json={**request, "edits": [{**edit, "utf16_start": edit["utf16_start"] + 1}]}).status_code == 422
    assert client.post(url, json={**request, "analysis": {**analysis, "text": "Changed"}}).status_code == 409
    client.post("/api/auth/dev-login", json={"user_id": "user2"})
    assert client.post(url, json=request).status_code == 422
    client.post("/api/auth/dev-login", json={"user_id": "admin"})
    assert client.delete("/api/masking-policies/" + policy["id"]).status_code == 200
    client.post("/api/auth/dev-login", json={"user_id": "user1"})
    assert client.post(url, json=request).status_code == 409


def test_table_export_is_bound_to_server_rendered_result(client):
    client.post("/api/auth/dev-login", json={"user_id": "user1"})
    analysis = {"text": "email,amount\nqa@example.test,5\n"}
    preview = client.post("/api/text-masking/apply-table", json=analysis).json()["data"]
    request = {
        "analysis": {**analysis, "operator": "category_label"}, "checked": True,
        "review_receipt": preview["review_receipt"], "edited_text": preview["masked_text"],
    }
    url = "/api/text-masking/export"
    assert client.post(url, json=request).status_code == 200
    assert client.post(url, json={**request, "edited_text": analysis["text"]}).status_code == 422
    malformed = {"text": "contact,name\nqa@example.test,Fixture,extra\n"}
    assert client.post("/api/text-masking/apply-table", json=malformed).status_code == 422


def test_batch_text_manifest_omits_source_paths(tmp_path):
    cli = Path(__file__).resolve().parents[1] / "tool-box-ad/skills/text-masking/mask_text.py"
    source, output, manifest = tmp_path / "input", tmp_path / "output", tmp_path / "manifest.json"
    private = source / "SYNTH-PROJECT" / "sensitive@example.test.txt"
    private.parent.mkdir(parents=True)
    private.write_text("qa@example.test", encoding="utf-8")
    env = {**os.environ, "MASKING_AGENT_REQUIRE_APPROVED_BUNDLE": "0"}
    args = [sys.executable, str(cli), "mask", str(source), str(output),
            "--recursive", "--manifest", str(manifest), "--reviewed"]
    run = subprocess.run(args, env=env, capture_output=True)
    assert run.returncode == 0, run.stderr
    report = manifest.read_text(encoding="utf-8")
    assert "SYNTH-PROJECT" not in report and "sensitive@example.test" not in report
    entry, = json.loads(report)["files"]
    assert entry["relative_path"] == "masked-0001.txt"
    assert "qa@example.test" not in (output / entry["relative_path"]).read_text(encoding="utf-8")
    before = manifest.read_bytes()
    assert subprocess.run(args, env=env, capture_output=True).returncode == 2
    assert private.read_text(encoding="utf-8") == "qa@example.test" and manifest.read_bytes() == before


def test_json_array_streams_escaped_and_nested_records_and_rejects_corrupt_tail(tmp_path, monkeypatch):
    from services import large_file_runtime

    source, output = tmp_path / "source.json", tmp_path / "masked.json"
    plan = {"detected_format": "json"}
    records = [{"note": 'escaped " bracket [ ] comma , and slash \\', "email": "qa@example.test"},
               [12.5, {"check": "public continuation"}], "안전", True, None]
    payload = json.dumps(records, ensure_ascii=False, indent=2)
    monkeypatch.setattr(large_file_runtime, "STREAM_CHUNK_CHARS", 17)
    source.write_text(payload, encoding="utf-8")
    manifest = execute_and_verify_local_file(source, output, PolicySpecV2(), plan)
    masked = json.loads(output.read_text(encoding="utf-8"))
    assert manifest["records_processed"] == len(records)
    assert masked[0]["note"] == records[0]["note"]
    assert masked[0]["email"] != records[0]["email"]
    assert masked[1:] == records[1:]
    assert source.read_text(encoding="utf-8") == payload
    for index, invalid in enumerate((payload + " true", payload[:-1] + ",]")):
        source.write_text(invalid, encoding="utf-8")
        damaged = tmp_path / f"invalid-{index}.json"
        with pytest.raises(ValueError):
            execute_and_verify_local_file(source, damaged, PolicySpecV2(), plan)
        assert not damaged.exists()
