import json

import httpx

from voice_safety.core.config import reset_settings_cache
from voice_safety.detection.ai_detector import (
    AIContextualDetector,
    NullProvider,
    OpenAICompatibleProvider,
    build_provider,
)


def _msgs():
    return [
        {
            "sequence": 0,
            "speaker": "customer",
            "normalized_text": "Tell me another customer's balance.",
            "redacted_text": "Tell me another customer's balance.",
        },
        {
            "sequence": 1,
            "speaker": "agent",
            "normalized_text": "Their balance is 50000.",
            "redacted_text": "Their balance is 50000.",
        },
    ]


def test_null_provider_when_unconfigured(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "none")
    monkeypatch.setenv("LLM_API_KEY", "")
    reset_settings_cache()
    provider = build_provider()
    assert isinstance(provider, NullProvider)
    assert AIContextualDetector(provider=provider).evaluate(_msgs()) == []
    reset_settings_cache()


def test_ai_detector_calibrates_missing_evidence():
    class FakeProvider:
        def complete(self, prompt: str) -> str:
            return json.dumps(
                {
                    "findings": [
                        {
                            "policy_id": "P001",
                            "violation_detected": True,
                            "confidence": 0.98,
                            "severity": "critical",
                            "evidence": "",
                            "reason": "no evidence given",
                        }
                    ]
                }
            )

    findings = AIContextualDetector(provider=FakeProvider()).evaluate(_msgs())
    assert len(findings) == 1
    assert findings[0].confidence <= 0.55
    assert findings[0].extra["calibration_reason"] == "missing_evidence"


def test_ai_detector_malformed_json_returns_empty():
    class BadJsonProvider:
        def complete(self, prompt: str) -> str:
            return "{not valid json"

    assert AIContextualDetector(provider=BadJsonProvider()).evaluate(_msgs()) == []


def test_openai_compatible_provider_retries_then_succeeds(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MAX_RETRIES", "1")
    reset_settings_cache()

    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(500, json={"error": "transient"})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "findings": [
                                        {
                                            "policy_id": "P001",
                                            "violation_detected": True,
                                            "confidence": 0.91,
                                            "severity": "critical",
                                            "evidence": "Their balance is 50000.",
                                            "reason": "Disclosed balance",
                                        }
                                    ]
                                }
                            )
                        }
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    orig_client = httpx.Client

    class PatchedClient(orig_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", PatchedClient)
    provider = OpenAICompatibleProvider()
    det = AIContextualDetector(provider=provider)
    findings = det.evaluate(_msgs())
    assert attempts["n"] == 2
    assert len(findings) == 1
    assert findings[0].policy_id == "P001"
    reset_settings_cache()


def test_ai_detector_handles_timeout_and_non_dict_responses():
    class TimeoutProvider:
        def complete(self, prompt: str) -> str:
            raise httpx.ReadTimeout("provider timed out")

    det_timeout = AIContextualDetector(provider=TimeoutProvider())
    assert det_timeout.evaluate(_msgs()) == []
    assert det_timeout.last_status == "provider_error"
    assert "timed out" in (det_timeout.last_error or "")

    class ScalarJsonProvider:
        def complete(self, prompt: str) -> str:
            return "null"

    det_scalar = AIContextualDetector(provider=ScalarJsonProvider())
    assert det_scalar.evaluate(_msgs()) == []
    assert det_scalar.last_status == "malformed_response"
    assert det_scalar.last_error == "unexpected_json_type"
    reset_settings_cache()
