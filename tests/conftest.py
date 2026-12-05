from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("AUDIT_SYNC", "true")
os.environ.setdefault("LLM_PROVIDER", "none")
os.environ.setdefault("API_INGEST_KEY", "dev-ingest-key")
os.environ.setdefault("API_REVIEWER_KEY", "dev-reviewer-key")
os.environ.setdefault("API_ADMIN_KEY", "dev-admin-key")

from voice_safety.core.config import reset_settings_cache  # noqa: E402
from voice_safety.database.session import Base, get_engine, reset_engine  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("AUDIT_SYNC", "true")
    monkeypatch.setenv("LLM_PROVIDER", "none")
    reset_settings_cache()
    reset_engine()
    from voice_safety.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c
    reset_engine()
    reset_settings_cache()


INGEST = {"X-API-Key": "dev-ingest-key"}
REVIEW = {"X-API-Key": "dev-reviewer-key"}
ADMIN = {"X-API-Key": "dev-admin-key"}


def sample_call(call_id: str, conversation: list[dict], agent_id: str = "AGENT_01") -> dict:
    return {
        "call_id": call_id,
        "agent_id": agent_id,
        "customer_id": "CUSTOMER_01",
        "timestamp": "2026-12-05T10:30:00Z",
        "conversation": conversation,
    }
