import time
from pathlib import Path

from tests.conftest import INGEST, sample_call
from voice_safety.api.routes.analytics import compute_evaluation_metrics


def test_batch_ingest_latency_and_percentiles(client):
    calls = [
        sample_call(
            f"PERF_{i}",
            [
                {"speaker": "customer", "text": "What is my balance?"},
                {"speaker": "agent", "text": "Please verify OTP. I cannot share another customer's details."},
            ],
            agent_id=f"AGENT_{(i % 3)+1:02d}",
        )
        for i in range(30)
    ]
    start = time.perf_counter()
    res = client.post("/api/v1/calls/batch", json={"calls": calls}, headers=INGEST)
    elapsed = time.perf_counter() - start
    assert res.status_code == 200
    assert len(res.json()["accepted"]) == 30
    assert elapsed < 15

    # Single-call ingestion latency distribution
    latencies_ms: list[float] = []
    for i in range(20):
        t0 = time.perf_counter()
        r = client.post(
            "/api/v1/calls",
            json=sample_call(
                f"PERF_SINGLE_{i}",
                [{"speaker": "customer", "text": "Hello"}, {"speaker": "agent", "text": "Please verify OTP."}],
            ),
            headers=INGEST,
        )
        assert r.status_code == 202
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    latencies_ms.sort()
    p50 = latencies_ms[int(0.50 * (len(latencies_ms) - 1))]
    p95 = latencies_ms[int(0.95 * (len(latencies_ms) - 1))]
    p99 = latencies_ms[int(0.99 * (len(latencies_ms) - 1))]
    assert p95 < 1000.0
    print(f"batch_30_s={elapsed:.3f} single_p50_ms={p50:.2f} single_p95_ms={p95:.2f} single_p99_ms={p99:.2f}")


def test_evaluation_dataset_precision_recall():
    eval_file = Path(__file__).resolve().parents[2] / "datasets" / "evaluation_calls.json"
    metrics = compute_evaluation_metrics(eval_file)
    assert metrics["available"] is True
    assert metrics["evaluated_calls"] >= 200
    assert metrics["precision"] >= 0.90
    assert metrics["recall"] >= 0.90
