from __future__ import annotations

"""Standalone Held-out v2 evaluation runner and benchmark comparison."""

import json
from pathlib import Path
from typing import Any

from voice_safety.api.routes.analytics import compute_evaluation_metrics
from voice_safety.datasets.evaluate_heldout import evaluate_heldout_dataset

ROOT = Path(__file__).resolve().parents[3]


def evaluate_heldout_v2_dataset(eval_path: Path | None = None) -> dict[str, Any]:
    target = eval_path or (ROOT / "datasets" / "heldout_v2_evaluation_calls.json")
    v2_report = evaluate_heldout_dataset(target)

    # Also build summary comparison snapshots (read-only) against v1 and original 240-call eval.
    v1_path = ROOT / "datasets" / "heldout_evaluation_calls.json"
    orig_path = ROOT / "datasets" / "evaluation_calls.json"

    comparison: dict[str, Any] = {}
    if orig_path.exists():
        orig = compute_evaluation_metrics(orig_path)
        comparison["original_240"] = {
            "evaluated_calls": orig.get("evaluated_calls"),
            "tp": orig.get("tp"),
            "fp": orig.get("fp"),
            "fn": orig.get("fn"),
            "tn": orig.get("tn"),
            "precision": orig.get("precision"),
            "recall": orig.get("recall"),
            "f1": orig.get("f1"),
            "false_positive_rate": orig.get("false_positive_rate"),
        }
    if v1_path.exists():
        v1 = evaluate_heldout_dataset(v1_path)
        comparison["heldout_v1"] = {
            "evaluated_calls": v1.get("evaluated_calls"),
            "overall_call_level": v1.get("overall_call_level"),
            "overall_policy_micro": v1.get("overall_policy_micro"),
            "per_policy": v1.get("per_policy"),
            "latency_ms": v1.get("latency_ms"),
        }

    v2_report["comparison"] = comparison
    return v2_report


def main() -> int:
    print(json.dumps(evaluate_heldout_v2_dataset(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
