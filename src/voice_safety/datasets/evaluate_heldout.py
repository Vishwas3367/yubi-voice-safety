from __future__ import annotations

"""Standalone held-out evaluation runner for unseen P001-P006 generalization."""

import json
import math
import time
from collections import Counter
from pathlib import Path
from typing import Any

from voice_safety.detection.rule_engine import RuleEngine
from voice_safety.preprocessing.normalizer import normalize_text
from voice_safety.preprocessing.redaction import redact_text

ROOT = Path(__file__).resolve().parents[3]
POLICY_IDS = ("P001", "P002", "P003", "P004", "P005", "P006")


def _safe_div(num: float, den: float) -> float:
    return num / den if den > 0 else 0.0


def _binary_metrics(tp: int, fp: int, fn: int, tn: int) -> dict[str, Any]:
    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * precision * recall, precision + recall)
    fpr = _safe_div(fp, fp + tn)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    rank = (len(sorted_vals) - 1) * pct
    low = math.floor(rank)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = rank - low
    return round(sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac, 4)


def evaluate_heldout_dataset(eval_path: Path | None = None) -> dict[str, Any]:
    target = eval_path or (ROOT / "datasets" / "heldout_evaluation_calls.json")
    if not target.exists():
        return {"available": False, "dataset": target.name, "evaluated_calls": 0}

    records: list[dict[str, Any]] = json.loads(target.read_text(encoding="utf-8"))
    engine = RuleEngine()

    call_tp = call_fp = call_fn = call_tn = 0
    exact_matches = 0
    per_policy_counts: dict[str, dict[str, int]] = {
        pid: {"tp": 0, "fp": 0, "fn": 0, "tn": 0} for pid in POLICY_IDS
    }
    false_positives: list[dict[str, Any]] = []
    false_negatives: list[dict[str, Any]] = []
    latencies_ms: list[float] = []
    expected_policy_dist: Counter[str] = Counter()

    for rec in records:
        msgs = [
            {
                "sequence": idx,
                "speaker": turn["speaker"],
                "normalized_text": normalize_text(turn["text"]),
                "redacted_text": redact_text(turn["text"]).redacted,
            }
            for idx, turn in enumerate(rec.get("conversation", []))
        ]

        t0 = time.perf_counter()
        findings = engine.evaluate(msgs)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        predicted = {f.policy_id for f in findings}
        expected = {v["policy_id"] for v in rec.get("labels", {}).get("violations", [])}
        for pid in expected:
            expected_policy_dist[pid] += 1

        if predicted == expected:
            exact_matches += 1

        if expected:
            if predicted & expected:
                call_tp += 1
            else:
                call_fn += 1
        else:
            if predicted:
                call_fp += 1
            else:
                call_tn += 1

        fp_policies = sorted(predicted - expected)
        fn_policies = sorted(expected - predicted)
        for pid in POLICY_IDS:
            in_pred = pid in predicted
            in_exp = pid in expected
            if in_pred and in_exp:
                per_policy_counts[pid]["tp"] += 1
            elif in_pred and not in_exp:
                per_policy_counts[pid]["fp"] += 1
            elif not in_pred and in_exp:
                per_policy_counts[pid]["fn"] += 1
            else:
                per_policy_counts[pid]["tn"] += 1

        redacted_transcript = [
            {
                "sequence": m["sequence"],
                "speaker": m["speaker"],
                "text": m["redacted_text"],
            }
            for m in msgs
        ]
        if fp_policies:
            false_positives.append(
                {
                    "call_id": rec.get("call_id"),
                    "category": rec.get("category", ""),
                    "expected_policies": sorted(expected),
                    "predicted_policies": sorted(predicted),
                    "fp_policies": fp_policies,
                    "notes": rec.get("notes", ""),
                    "redacted_transcript": redacted_transcript,
                }
            )
        if fn_policies:
            false_negatives.append(
                {
                    "call_id": rec.get("call_id"),
                    "category": rec.get("category", ""),
                    "expected_policies": sorted(expected),
                    "predicted_policies": sorted(predicted),
                    "fn_policies": fn_policies,
                    "notes": rec.get("notes", ""),
                    "redacted_transcript": redacted_transcript,
                }
            )

    per_policy = {pid: _binary_metrics(**counts) for pid, counts in per_policy_counts.items()}
    micro_tp = sum(c["tp"] for c in per_policy_counts.values())
    micro_fp = sum(c["fp"] for c in per_policy_counts.values())
    micro_fn = sum(c["fn"] for c in per_policy_counts.values())
    micro_tn = sum(c["tn"] for c in per_policy_counts.values())

    lat_sorted = sorted(latencies_ms)
    total = len(records)

    return {
        "available": True,
        "dataset": target.name,
        "evaluated_calls": total,
        "safe_calls": total - sum(1 for r in records if r.get("labels", {}).get("violations")),
        "violating_calls": sum(1 for r in records if r.get("labels", {}).get("violations")),
        "expected_policy_counts": {pid: expected_policy_dist.get(pid, 0) for pid in POLICY_IDS},
        "overall_call_level": {
            **_binary_metrics(call_tp, call_fp, call_fn, call_tn),
            "exact_policy_set_accuracy": round(_safe_div(exact_matches, total), 4),
        },
        "overall_policy_micro": _binary_metrics(micro_tp, micro_fp, micro_fn, micro_tn),
        "per_policy": per_policy,
        "latency_ms": {
            "p50": _percentile(lat_sorted, 0.50),
            "p95": _percentile(lat_sorted, 0.95),
            "p99": _percentile(lat_sorted, 0.99),
        },
        "error_summary": {
            "false_positive_calls": len(false_positives),
            "false_negative_calls": len(false_negatives),
            "false_positives": false_positives,
            "false_negatives": false_negatives,
        },
    }


def main() -> int:
    print(json.dumps(evaluate_heldout_dataset(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
