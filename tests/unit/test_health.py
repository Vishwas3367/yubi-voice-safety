from tests.conftest import INGEST


def test_health(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["database"] == "ok"
    assert body["audit_sync"] is True


def test_auth_required(client):
    res = client.post("/api/v1/calls", json={})
    assert res.status_code == 401
