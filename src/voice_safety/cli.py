from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from voice_safety.api.schemas import CallIngest
from voice_safety.bootstrap import init_database
from voice_safety.core.config import get_settings
from voice_safety.core.logging import configure_logging
from voice_safety.database.models import Call
from voice_safety.database.session import session_scope
from voice_safety.datasets.generate import write_datasets
from voice_safety.ingestion.service import IngestionService
from voice_safety.audit.service import AuditOrchestrator

ROOT = Path(__file__).resolve().parents[2]


def seed(path: Path | None = None, limit: int | None = 40) -> int:
    init_database()
    target = path or (ROOT / "datasets" / "evaluation_calls.json")
    if not target.exists():
        write_datasets()
    records = json.loads(target.read_text())
    if limit:
        records = records[:limit]
    count = 0
    with session_scope() as db:
        svc = IngestionService(db)
        orch = AuditOrchestrator(db)
        for rec in records:
            payload = CallIngest.model_validate({k: rec[k] for k in ("call_id", "agent_id", "customer_id", "timestamp", "conversation")})
            call, run, duplicate = svc.ingest(payload)
            if not duplicate:
                db.flush()
                call = db.query(Call).filter(Call.id == call.id).one()
                orch.run(call, run)
                count += 1
    return count


def evaluate() -> None:
    import time
    from voice_safety.api.routes.analytics import compute_evaluation_metrics
    from voice_safety.detection.rule_engine import RuleEngine
    from voice_safety.preprocessing.normalizer import normalize_text

    target = ROOT / "datasets" / "evaluation_calls.json"
    if not target.exists():
        write_datasets()
    records = json.loads(target.read_text())
    engine = RuleEngine()
    latencies_ms: list[float] = []
    for rec in records:
        msgs = [
            {
                "sequence": idx,
                "speaker": turn["speaker"],
                "normalized_text": normalize_text(turn["text"]),
                "redacted_text": normalize_text(turn["text"]),
            }
            for idx, turn in enumerate(rec.get("conversation", []))
        ]
        t0 = time.perf_counter()
        engine.evaluate(msgs)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    latencies_ms.sort()
    n = len(latencies_ms)
    metrics = compute_evaluation_metrics(target)
    metrics["p50_rule_ms"] = round(latencies_ms[int(0.50 * (n - 1))], 4) if n else 0.0
    metrics["p95_rule_ms"] = round(latencies_ms[int(0.95 * (n - 1))], 4) if n else 0.0
    metrics["p99_rule_ms"] = round(latencies_ms[int(0.99 * (n - 1))], 4) if n else 0.0
    print(json.dumps(metrics, indent=2))


def evaluate_heldout() -> None:
    from voice_safety.datasets.evaluate_heldout import evaluate_heldout_dataset

    print(json.dumps(evaluate_heldout_dataset(), indent=2))


def evaluate_heldout_v2() -> None:
    from voice_safety.datasets.evaluate_heldout_v2 import evaluate_heldout_v2_dataset

    print(json.dumps(evaluate_heldout_v2_dataset(), indent=2))


def demo() -> None:
    configure_logging()
    write_datasets()
    n = seed(limit=25)
    print(f"Seeded and audited {n} evaluation calls (rule-only mode).")
    print("Start API: uv run uvicorn voice_safety.main:app --host 0.0.0.0 --port 8000")
    print("Health: GET /api/v1/health")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="voice-safety")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("seed")
    sub.add_parser("demo")
    sub.add_parser("evaluate")
    sub.add_parser("evaluate-heldout")
    sub.add_parser("evaluate-heldout-v2")
    gen = sub.add_parser("generate-data")
    gen.add_argument("-n", type=int, default=1200)
    args = parser.parse_args(argv)
    if args.cmd == "seed":
        print(seed())
        return 0
    if args.cmd == "demo":
        demo()
        return 0
    if args.cmd == "evaluate":
        evaluate()
        return 0
    if args.cmd == "evaluate-heldout":
        evaluate_heldout()
        return 0
    if args.cmd == "evaluate-heldout-v2":
        evaluate_heldout_v2()
        return 0
    if args.cmd == "generate-data":
        write_datasets(args.n)
        print("Wrote datasets/")
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
