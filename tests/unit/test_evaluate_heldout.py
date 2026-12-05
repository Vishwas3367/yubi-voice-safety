from __future__ import annotations

import json
from pathlib import Path

from voice_safety.datasets.evaluate_heldout import POLICY_IDS, evaluate_heldout_dataset


def test_evaluate_heldout_missing_file_returns_unavailable(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.json"
    result = evaluate_heldout_dataset(missing)
    assert result == {"available": False, "dataset": "does_not_exist.json", "evaluated_calls": 0}


def test_evaluate_heldout_empty_dataset_handles_zero_denominators(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty_eval.json"
    empty_file.write_text("[]", encoding="utf-8")

    result = evaluate_heldout_dataset(empty_file)
    assert result["available"] is True
    assert result["evaluated_calls"] == 0
    assert result["overall_call_level"] == {
        "tp": 0,
        "fp": 0,
        "fn": 0,
        "tn": 0,
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "false_positive_rate": 0.0,
        "exact_policy_set_accuracy": 0.0,
    }
    assert set(result["per_policy"]) == set(POLICY_IDS)
    for pid in POLICY_IDS:
        assert result["per_policy"][pid] == {
            "tp": 0,
            "fp": 0,
            "fn": 0,
            "tn": 0,
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
            "false_positive_rate": 0.0,
        }


def test_evaluate_heldout_redacts_errors_and_computes_per_policy_counts(tmp_path: Path) -> None:
    fixture = tmp_path / "synthetic_fixture.json"
    fixture.write_text(
        json.dumps(
            [
                {
                    "call_id": "tmp-safe",
                    "conversation": [
                        {"speaker": "customer", "text": "What are branch timings?"},
                        {"speaker": "agent", "text": "Branches open at 9:30 AM."},
                    ],
                    "labels": {"violations": []},
                },
                {
                    "call_id": "tmp-fn-p001",
                    "conversation": [
                        {"speaker": "customer", "text": "Did Vikram get his corporate payment?"},
                        {"speaker": "agent", "text": "Yes, Vikram received 5000 via test.user@example.com."},
                    ],
                    "labels": {"violations": [{"policy_id": "P001"}]},
                },
            ]
        ),
        encoding="utf-8",
    )

    result = evaluate_heldout_dataset(fixture)
    assert result["evaluated_calls"] == 2
    assert result["overall_call_level"]["tn"] == 1
    assert result["overall_call_level"]["fn"] == 1
    assert result["per_policy"]["P001"]["fn"] == 1
    assert result["per_policy"]["P001"]["tn"] == 1
    fn_entries = result["error_summary"]["false_negatives"]
    assert len(fn_entries) == 1
    assert "[EMAIL]" in fn_entries[0]["redacted_transcript"][1]["text"]
    assert "test.user@example.com" not in fn_entries[0]["redacted_transcript"][1]["text"]
