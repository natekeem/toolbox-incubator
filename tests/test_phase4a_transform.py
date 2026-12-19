from test_phase3_features import client


def test_operator_preview_preserves_signed_required_regions(client):
    client.post("/api/auth/dev-login", json={"user_id": "user1"})
    analysis = {"text": "Public example qa@example.test", "detection_mode": "fast"}
    result = client.post("/api/text-masking/mask", json=analysis).json()["data"]
    required = next(hit for hit in result["detections"] if hit["mandatory"])
    payload = {
        "analysis": analysis, "review_receipt": result["review_receipt"], "operator": "pseudonym",
        "spans": [{"id": "manual", "category": "person_name", "utf16_start": 0, "utf16_end": 6}],
    }
    response = client.post("/api/text-masking/transform", json=payload)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["data"]["manual"] != "Public"
    payload["spans"][0].update(utf16_start=required["utf16_start"], utf16_end=required["utf16_end"])
    assert client.post("/api/text-masking/transform", json=payload).status_code == 422
