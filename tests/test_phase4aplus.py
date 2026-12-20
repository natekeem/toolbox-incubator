
"""Regression for optional sharing, version guards, and server-verified table formats."""
import csv
import io

from test_phase3_features import client, login


def make_policy(client, title="Synthetic optional policy"):
    reply = client.post("/api/masking-policies", json={
        "title": title, "rules_v2": [{"id": "qa.optional", "type": "regex",
                                     "pattern": r"\bQA-SHARE-[0-9]{4}\b", "category": "custom_sensitive"}],
    })
    assert reply.status_code == 201, reply.text
    return reply.json()["data"]["id"]


def test_share_is_admin_published_and_opt_in(client):
    login(client, "user1")
    original = make_policy(client)
    scope_change = client.put(f"/api/masking-policies/{original}", json={"scope": "corporate_shared"})
    assert scope_change.status_code == 403
    request = client.post(f"/api/masking-policies/{original}/share-request").json()["data"]
    review = f"/api/masking-policies/share-requests/{request['id']}/review?approved=true"
    assert client.post(review, json={}).status_code == 403

    login(client, "user2")
    assert client.get(f"/api/masking-policies/{original}").status_code == 403
    assert client.get("/api/masking-policies/share-requests").json()["data"]["requests"] == []
    assert client.get("/api/masking-policies").json()["data"]["shared_policies"] == []

    login(client, "admin")
    published = client.post(review, json={})
    assert published.status_code == 200, published.text
    shared = published.json()["data"]["published_id"]
    assert shared != original
    assert client.post(review, json={}).status_code == 409

    login(client, "user2")
    assert client.get(f"/api/masking-policies/{shared}").json()["data"]["scope"] == "corporate_shared"
    assert client.put(f"/api/masking-policies/{shared}", json={"title": "Unauthorized edit"}).status_code == 403
    assert client.delete(f"/api/masking-policies/{shared}").status_code == 403
    options = client.get("/api/masking-policies/options").json()["data"]["policies"]
    assert any(option["id"] == shared and option["source"] == "corporate_shared" for option in options)
    payload = {"text": "QA-SHARE-1234", "include_user_defaults": False, "preset_ids": []}
    implicit = client.post("/api/text-masking/mask", json=payload).json()["data"]
    explicit = client.post("/api/text-masking/mask", json={**payload, "policy_ids": [shared]}).json()["data"]
    assert not any(hit["category"] == "custom_sensitive" for hit in implicit["detections"])
    assert any(hit["category"] == "custom_sensitive" for hit in explicit["detections"])


def test_review_stale_share_request_leaves_nothing_published(client):
    login(client, "user1")
    original = make_policy(client)
    request = client.post(f"/api/masking-policies/{original}/share-request").json()["data"]
    assert client.put(f"/api/masking-policies/{original}", json={"title": "Synthetic updated title"}).status_code == 200
    login(client, "admin")
    response = client.post(f"/api/masking-policies/share-requests/{request['id']}/review?approved=true", json={})
    assert response.status_code == 409
    assert client.get("/api/masking-policies").json()["data"]["shared_policies"] == []
    assert client.get("/api/masking-policies/share-requests").json()["data"]["requests"][0]["status"] == "pending"


def test_indexed_table_export_keeps_structure_and_server_review(client):
    login(client, "user1")
    text = 'id,id,drop,count,formula\nTEST-0142,private,x,12.4,=1+1\nTEST-0142,other,y,12.7,"@value"\n'
    payload = {"text": text, "include_user_defaults": False, "preset_ids": [], "policy_ids": [], "sensitivity": 65}
    masked = client.post("/api/text-masking/apply-table", json={
        **payload, "delimiter": ",", "default_operator": "category_label", "columns": [
            {"index": 0, "action": "mask", "operator": "pseudonym", "header": "synthetic-group"},
            {"index": 2, "action": "drop"},
        ],
    })
    assert masked.status_code == 200, masked.text
    data = masked.json()["data"]
    assert data["source_columns"] == [0, 1, 3, 4]
    rows = data["preview_rows"]
    assert rows[0][0] == rows[1][0] != "TEST-0142"
    assert rows[0][2] == "12.4" and rows[0][-1].startswith("'=")
    export = {"analysis": {**payload, "operator": "category_label"}, "checked": True,
              "review_receipt": data["review_receipt"], "edited_text": data["masked_text"]}
    for fmt, delimiter in (("csv", ","), ("tsv", "\t"), ("txt", "\t")):
        result = client.post("/api/text-masking/export", json={**export, "table_format": fmt})
        assert result.status_code == 200, result.text
        parsed = list(csv.reader(io.StringIO(result.json()["data"]["masked_text"]), delimiter=delimiter))
        assert parsed == [["synthetic-group", "id", "count", "formula"], *rows]
    assert client.post("/api/text-masking/export", json={**export, "edited_text": text, "table_format": "tsv"}).status_code == 422
    login(client, "user2")
    assert client.post("/api/text-masking/export", json={**export, "table_format": "csv"}).status_code == 422




def test_bundled_policy_improvement_needs_admin_and_rolls_back(client):
    login(client, "user1")
    response = client.post("/api/masking-policies/learning/feedback", json={
        "feedback_type": "false_negative", "category": "project_id",
        "scope": "global_proposal", "policy_id": "preset.biz-tabular-data",
        "ephemeral_token": "SYN-8731", "auto_generate_candidate": True,
        "positive_examples": ["SYN-8731"], "negative_examples": ["Public routine"],
    })
    assert response.status_code == 201 or response.status_code == 200, response.text
    candidate = response.json()["data"]["candidate"]
    assert candidate["target_scope"] == "organization_proposal"
    review = f"/api/masking-policies/learning/candidates/{candidate['id']}/review"
    rollback = f"/api/masking-policies/learning/candidates/{candidate['id']}/rollback"
    assert client.post(review, json={"action": "approve"}).status_code == 403
    assert client.post(review, json={"action": "reject"}).status_code == 403
    login(client, "user2")
    assert client.post(review, json={"action": "approve"}).status_code == 403
    login(client, "admin")
    started = client.post(review, json={"action": "start_review"})
    assert started.json()["data"]["status"] == "in_review"
    tested = client.post(review, json={"action": "test", "positive_examples": ["SYN-8731"],
                                       "negative_examples": ["Public routine"]})
    assert tested.json()["data"]["status"] == "tested"
    approved = client.post(review, json={"action": "approve"})
    assert approved.status_code == 200, approved.text
    data = approved.json()["data"]
    policy_id = data["target_policy_id"]
    assert client.get(f"/api/masking-policies/{policy_id}").json()["data"]["scope"] == "corporate_mandatory"
    assert data["test_report"]["positive_matched"] == 1
    assert data["test_report"]["false_positive_count"] == 0
    login(client, "user1")
    assert client.post(rollback).status_code == 403
    login(client, "admin")
    reverted = client.post(rollback)
    assert reverted.status_code == 200, reverted.text
    assert reverted.json()["data"]["status"] == "rolled_back"
    assert client.get(f"/api/masking-policies/{policy_id}").json()["data"]["version"] == 2
