"""Phase 3 tests: Shared Masking Core, Policy Manager, Rule Builder, Learning, Recipes, Large-file runtime, CLI."""
from __future__ import annotations

import asyncio
import json
import secrets
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tool-box-ad"))

from services import masking_policy_service  # noqa: E402
from services.large_file_runtime import (  # noqa: E402
    apply_tabular_masking_plan,
    build_execution_plan,
    execute_and_verify_local_file,
    inspect_local_file,
)
from services.masking_core import (  # noqa: E402
    OperatorSettings,
    PolicySpecV2,
    RuleSpecV2,
    SharedMaskingEngine,
    build_policy_bundle,
    map_ocr_blocks_to_regions,
    verify_policy_bundle_integrity,
)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOOLBOX_SQLITE_PATH", str(tmp_path / "p3.sqlite"))
    monkeypatch.setenv("TOOLBOX_DEV_AUTH", "1")
    monkeypatch.setenv("TOOLBOX_AUTH_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("PAIRDROP_ASSERTION_SECRET", secrets.token_hex(32))
    monkeypatch.delenv("MASKING_LLM_BASE_URL", raising=False)
    from app import create_app
    from core import db

    db._initialized_paths.clear()
    masking_policy_service.reset_dev_schema_cache()
    with TestClient(create_app()) as c:
        yield c


def login(c, uid):
    assert c.post("/api/auth/dev-login", json={"user_id": uid}).status_code == 200


def run(text, rules=(), **kw):
    pol = PolicySpecV2(enable_text_llm=False, rules=list(rules))
    return asyncio.run(SharedMaskingEngine().analyze(text, pol, mode=kw.pop("mode", "balanced"), **kw))


def test_core_evasion_offsets_and_antifp():
    kw = RuleSpecV2(id="k", type="keyword", category="product_project", values=["PROJECT-ALPHA", "PROJECT-TITAN"])
    ctx = RuleSpecV2(id="c", type="context", category="process_recipe", values=["Recipe:"])
    text = (
        "🚀 PROJECT-\u200bALPHA / ＰＲＯＪＥＣＴ－ＴＩＴＡＮ\n"
        + unicodedata.normalize("NFD", "연락처: 010.4455.8899") + "\n"
        "Recipe:\n  940C, N2 1200 sccm\n"
        "Pasta Recipe: boil water with salt\n"
        "version 2.4.10.1 and OID 1.3.6.1"
    )
    r = run(text, [kw, ctx])
    m = r["masked_text"]
    assert "ALPHA" not in m and "TITAN" not in m and "940C" not in m
    assert "Pasta Recipe: boil water with salt" in m
    assert "2.4.10.1" in m and "1.3.6.1" in m
    u16 = text.encode("utf-16-le")
    for d in r["detections"]:
        assert text[d["start"]:d["end"]] == u16[d["utf16_start"] * 2:d["utf16_end"] * 2].decode("utf-16-le")
        assert "replacement" in d and d["policy_version"] and d["detector_version"]


def test_mandatory_not_disabled_by_sensitivity_and_partial_forbidden():
    text = "주민번호: 900101-1234567 token=abc123secret"
    r = run(text, sensitivity=0, operator_settings=OperatorSettings(default_operator="partial_mask"))
    assert "900101-1234567" not in r["masked_text"]
    assert "abc123secret" not in r["masked_text"]
    assert all(d["applied_operator"] != "partial_mask" for d in r["detections"] if d["forbid_partial_or_reversible"])


def test_pseudonym_consistent_and_hmac():
    text = "담당 김민수 책임, 김민수 책임 재확인"
    r = run(text, operator_settings=OperatorSettings(default_operator="pseudonym", pseudonym_seed=1))
    assert "김민수" not in r["masked_text"]
    r2 = run(text, operator_settings=OperatorSettings(default_operator="hmac_token", hmac_secret=b"k" * 32))
    assert "[TOK:" in r2["masked_text"]


def test_llm_unavailable_flagged_partial():
    pol = PolicySpecV2(enable_text_llm=True)
    r = asyncio.run(SharedMaskingEngine().analyze("홍길동 연락 user1@example.com", pol, mode="ai_precision"))
    assert r["status"] == "partial" and "text_llm_unavailable" in r["warnings"]
    assert "user1@example.com" not in r["masked_text"]
    assert r["engine_capabilities"]["semantic_llm_ready"] is False


def test_ocr_bridge_and_bundle():
    res = map_ocr_blocks_to_regions(
        [{"block_id": "b1", "text": "사번: EMP-2026-0412", "bbox": [40, 80, 380, 112]}],
        image_width=800, image_height=400, policy_v2=PolicySpecV2(),
    )
    assert res["regions"] and res["coordinate_system"] == "pixel_xyxy_exclusive"
    b = build_policy_bundle(PolicySpecV2(), bundle_id="x", sources=["builtin"], signing_secret=b"s" * 32)
    assert verify_policy_bundle_integrity(b, signing_secret=b"s" * 32) == (True, "ok")
    b["policy_v1"]["padding_px"] = 9
    assert verify_policy_bundle_integrity(b, signing_secret=b"s" * 32)[0] is False


def test_tabular_and_formula_and_dropped(tmp_path):
    csv_text = "사번,성명,메모\nEMP-2026-0412,홍길동,=CMD|calc\nEMP-2026-0819,최유진,ok\n"
    out = apply_tabular_masking_plan(csv_text, PolicySpecV2(), drop_columns=["사번"], mask_all_in_columns=["성명"])
    assert "사번" not in out["masked_text"].splitlines()[0]
    assert "홍길동" not in out["masked_text"] and "'=CMD" in out["masked_text"]

    src = tmp_path / "a.csv"
    src.write_text(csv_text, encoding="utf-8")
    dst = tmp_path / "out.csv"
    pol = PolicySpecV2()
    plan = build_execution_plan(inspect_local_file(src, pol), pol)
    man = execute_and_verify_local_file(src, dst, pol, plan)
    assert man["verified_clean"] and "EMP-2026" not in dst.read_text(encoding="utf-8")


def test_streaming_chunk_boundary(tmp_path):
    src = tmp_path / "big.log"
    line = "normal line without secrets here ok\n"
    body = line * 2000
    # place an email exactly around the 65,536 char chunk boundary
    pos = 65_536 - 8
    body = body[:pos] + " user1@example.com " + body[pos:]
    src.write_text(body, encoding="utf-8")
    dst = tmp_path / "big.out"
    pol = PolicySpecV2()
    plan = build_execution_plan(inspect_local_file(src, pol), pol)
    execute_and_verify_local_file(src, dst, pol, plan)
    assert "user1@example.com" not in dst.read_text(encoding="utf-8")


def test_xlsx_rejected(tmp_path):
    f = tmp_path / "a.xlsx"
    f.write_bytes(b"PK\x03\x04")
    with pytest.raises(ValueError):
        inspect_local_file(f, PolicySpecV2())


def test_policy_versions_restore_isolation_and_mandatory(client):
    login(client, "user1")
    c = client.post("/api/masking-policies", json={
        "title": "P1", "rules_v2": [{"id": "u.kw", "type": "keyword", "category": "project_id", "values": ["ZZ-ONE"]}],
    })
    assert c.status_code == 201
    pid = c.json()["data"]["id"]
    u = client.put(f"/api/masking-policies/{pid}", json={
        "rules_v2": [{"id": "u.kw", "type": "keyword", "category": "project_id", "values": ["ZZ-TWO"]}],
    })
    assert u.json()["data"]["version"] == 2
    d = client.get(f"/api/masking-policies/{pid}/diff?from_version=1&to_version=2").json()["data"]
    assert d["rule_diff"]["modified_count"] == 1
    rs = client.post(f"/api/masking-policies/{pid}/restore", json={"target_version": 1}).json()["data"]
    assert rs["version"] == 3 and rs["rules_v2"][0]["values"] == ["ZZ-ONE"]
    assert len(client.get(f"/api/masking-policies/{pid}/versions").json()["data"]["versions"]) == 3

    # reserved / mandatory IDs rejected
    bad = client.post("/api/masking-policies", json={
        "title": "bad", "rules_v2": [{"id": "pii.identity.rrn", "type": "keyword", "category": "x", "values": ["a"]}],
    })
    assert bad.status_code == 422
    # non-admin cannot create corporate policy
    assert client.post("/api/masking-policies", json={"title": "c", "scope": "corporate_mandatory"}).status_code == 403

    login(client, "user2")
    assert client.get(f"/api/masking-policies/{pid}").status_code == 403
    assert client.get(f"/api/masking-policies/{pid}/versions").status_code == 403
    assert client.post(f"/api/masking-policies/{pid}/restore", json={"target_version": 1}).status_code == 403

    # admin corporate mandatory policy applies to everyone and cannot be weakened
    login(client, "admin")
    cp = client.post("/api/masking-policies", json={
        "title": "Corp", "scope": "corporate_mandatory",
        "rules_v2": [{"id": "corp.kw", "type": "keyword", "category": "project_id", "values": ["CORP-SECRET-1"]}],
    })
    assert cp.status_code == 201
    login(client, "user2")
    m = client.post("/api/text-masking/mask", json={"text": "see CORP-SECRET-1", "detection_mode": "fast"}).json()["data"]
    assert "CORP-SECRET-1" not in m["masked_text"]
    assert any(d["mandatory"] for d in m["detections"])
    assert client.put(f"/api/masking-policies/{cp.json()['data']['id']}", json={"enabled": False}).status_code == 403


def test_v1_wire_stays_valid_with_all_presets(client):
    login(client, "user1")
    opts = client.get("/api/masking-policies/options").json()["data"]["policies"]
    assert len(opts) >= 20
    for o in opts:
        v = o["value"]
        assert v["version"] == "1.0" and len(v["rules"]) <= 50
        assert len(json.dumps(v).encode()) <= 65536
        from models.masking_policy import Policy
        Policy.model_validate(v)


def test_rule_builder_infer_and_redos(client):
    login(client, "user1")
    r = client.post("/api/masking-policies/rule-builder/infer", json={
        "category": "equipment_id",
        "positive_examples": ["WFR-LOT-7721", "WFR-LOT-8840"],
        "negative_examples": ["WFR-SAMPLE"],
        "sample_snippet": "배치코드: WFR-LOT-7721",
    }).json()["data"]
    rx = next(c for c in r["candidates"] if c["rule_v2"]["type"] == "regex")
    assert rx["evaluation"]["positive_matched"] == 2 and rx["evaluation"]["false_positive_count"] == 0
    bad = client.post("/api/masking-policies/rule-builder/test", json={
        "rule": {"id": "r.bad", "type": "regex", "category": "x", "pattern": "((a+)+)+b"},
        "positive_examples": ["a" * 40 + "b"],
    }).json()["data"]
    assert bad["ready_for_approval"] is False


def test_learning_flow_approve_rollback_privacy(client):
    login(client, "user1")
    fb = client.post("/api/masking-policies/learning/feedback", json={
        "feedback_type": "false_negative", "category": "equipment_id",
        "ephemeral_token": "LOT-GAA3-9910", "positive_examples": ["LOT-GAA3-9910", "LOT-GAA3-1234"],
    })
    assert fb.status_code == 201
    data = fb.json()["data"]
    assert data["raw_text_stored"] is False and "9910" not in json.dumps(data["generalized_shape"])
    cand = data["candidate"]
    assert cand and cand["status"] == "pending"

    # raw token not persisted anywhere in DB
    import sqlite3
    import os
    con = sqlite3.connect(os.environ["TOOLBOX_SQLITE_PATH"])
    dump = "\n".join(str(r) for t in ("toolbox_masking_feedback",) for r in con.execute(f"select * from {t}"))
    con.close()
    assert "GAA3-9910" not in dump

    # other user cannot review
    login(client, "user2")
    assert client.post(f"/api/masking-policies/learning/candidates/{cand['id']}/review",
                       json={"action": "approve"}).status_code == 403
    login(client, "user1")
    assert client.get("/api/masking-policies/learning/dashboard?admin_view=true").status_code == 403
    assert client.post(f"/api/masking-policies/learning/candidates/{cand['id']}/review",
                       json={"action": "approve"}).status_code == 403
    login(client, "admin")
    assert client.get("/api/masking-policies/learning/dashboard?admin_view=true").status_code == 200
    ap = client.post(f"/api/masking-policies/learning/candidates/{cand['id']}/review", json={"action": "approve"})
    assert ap.status_code == 200 and ap.json()["data"]["status"] == "approved"
    pid = ap.json()["data"]["target_policy_id"]
    assert client.get(f"/api/masking-policies/{pid}").status_code == 403
    login(client, "user1")
    m = client.post("/api/text-masking/mask", json={"text": "LOT-GAA3-5555 done", "detection_mode": "fast"}).json()["data"]
    assert "GAA3-5555" not in m["masked_text"]
    assert client.post(f"/api/masking-policies/learning/candidates/{cand['id']}/rollback").status_code == 403
    login(client, "admin")
    rb = client.post(f"/api/masking-policies/learning/candidates/{cand['id']}/rollback")
    assert rb.json()["data"]["status"] == "rolled_back"
    login(client, "user1")
    pol = client.get(f"/api/masking-policies/{pid}").json()["data"]
    assert all(r["id"] != cand["rule_v2"]["id"] for r in pol["rules_v2"])


def test_recipe_crud_isolation(client):
    login(client, "user1")
    r = client.post("/api/masking-policies/recipes", json={
        "title": "MES", "default_operator": "pseudonym", "drop_columns": ["사번"], "preset_ids": ["preset.biz-mes-equip-log"],
    })
    assert r.status_code == 201
    rid = r.json()["data"]["id"]
    assert client.get(f"/api/masking-policies/recipes/{rid}").json()["data"]["drop_columns"] == ["사번"]
    login(client, "user2")
    assert client.get(f"/api/masking-policies/recipes/{rid}").status_code == 403
    assert client.delete(f"/api/masking-policies/recipes/{rid}").status_code == 403


def test_table_endpoints_and_no_store(client):
    login(client, "user1")
    csv_text = "성명,연락처\n홍길동,010-1234-5678\n"
    i = client.post("/api/text-masking/inspect-table", json={"text": csv_text})
    assert i.headers["cache-control"] == "no-store"
    assert any(c["recommended_sensitive"] for c in i.json()["data"]["columns"])
    a = client.post("/api/text-masking/apply-table", json={"text": csv_text, "mask_all_in_columns": ["성명"]}).json()["data"]
    assert "홍길동" not in a["masked_text"] and "010-1234-5678" not in a["masked_text"]
    caps = client.get("/api/text-masking/capabilities").json()["data"]
    assert caps["semantic_llm_ready"] is False


def test_agent_cli_local_flow(tmp_path):
    cli = ROOT / "tool-box-ad" / "skills" / "text-masking" / "mask_text.py"
    src = tmp_path / "in.log"
    src.write_text("user1@example.com PROJECT-ALPHA token=zzz999\n", encoding="utf-8")
    bundle = tmp_path / "b.json"
    py = sys.executable
    r = subprocess.run([py, str(cli), "policy-export", str(bundle), "--offline-local", "--preset", "preset.semi-project-equip"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = tmp_path / "out.log"
    man = tmp_path / "m.json"
    r = subprocess.run([py, str(cli), "mask", str(src), str(out), "--bundle", str(bundle), "--allow-unsigned-local", "--manifest", str(man), "--reviewed"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    txt = out.read_text(encoding="utf-8")
    assert "user1@example.com" not in txt and "PROJECT-ALPHA" not in txt and "zzz999" not in txt
    assert json.loads(man.read_text())["verified_clean"] is True
    # no --reviewed -> blocked
    r = subprocess.run([py, str(cli), "mask", str(src), str(tmp_path / "x.log"), "--bundle", str(bundle)], capture_output=True, text=True)
    assert r.returncode == 2
    # tampered bundle rejected
    d = json.loads(bundle.read_text()); d["policy_v1"]["padding_px"] = 11; bundle.write_text(json.dumps(d))
    r = subprocess.run([py, str(cli), "mask", str(src), str(tmp_path / "y.log"), "--bundle", str(bundle), "--allow-unsigned-local", "--reviewed"], capture_output=True, text=True)
    assert r.returncode == 2
