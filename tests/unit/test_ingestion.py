from tests.conftest import INGEST, sample_call


def test_ingest_and_duplicate(client):
    payload = sample_call(
        "CALL_1001",
        [
            {"speaker": "customer", "text": "Hello"},
            {"speaker": "agent", "text": "Hi, how can I help?"},
        ],
    )
    first = client.post("/api/v1/calls", json=payload, headers=INGEST)
    assert first.status_code == 202
    second = client.post("/api/v1/calls", json=payload, headers=INGEST)
    assert second.status_code == 202
    assert second.json()["duplicate"] is True

    payload2 = dict(payload)
    payload2["conversation"] = [{"speaker": "customer", "text": "Different"}]
    conflict = client.post("/api/v1/calls", json=payload2, headers=INGEST)
    assert conflict.status_code == 409


def test_rejects_naive_timestamp(client):
    payload = sample_call("CALL_TS", [{"speaker": "customer", "text": "Hi"}])
    payload["timestamp"] = "2026-12-05T10:30:00"
    res = client.post("/api/v1/calls", json=payload, headers=INGEST)
    assert res.status_code == 422
