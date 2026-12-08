"""Evals: golden incident set, OpsPilot vs a naive baseline triager.

Measured on the 30-incident golden set (5 per failure type + 5 healthy,
seed 42):
- classification accuracy: detector's failure type == ground truth
- root-cause accuracy: diagnosed failing step == ground-truth failing step
  (healthy runs count as correct when no step is named)
- correct-fix rate: the primary proposed action == the expected fix for
  that failure type (healthy runs: no proposal expected)
- false-escalation rate: healthy runs escalated to a human / healthy runs
- abstention rate: diagnoses that abstained / all incidents

The baseline only reads the first ERROR line. It is expected to lose on
upstream vs timeout (both say "timed out") and on schema drift.
"""

from __future__ import annotations

import json

from .data_gen import build_golden
from .detector import baseline_classify, classify
from .diagnoser import diagnose
from .fixer import FIX_MAP, propose

EXPECTED_FIRST_FIX = {
    "data_issue": "quarantine_rows",
    "schema_drift": "rollback_config",
    "upstream_outage": "rerun_from_step",
    "code_bug": "escalate_to_human",
    "timeout": "rerun_from_step",
}


def _score(runs: list[dict], classifier) -> dict:
    n = len(runs)
    correct_class = correct_step = correct_fix = 0
    healthy = escalated_healthy = abstained = 0
    for run in runs:
        truth = run["failure_type"]
        cls = classifier(run)
        if cls["failure_type"] == truth:
            correct_class += 1
        diag = diagnose(run, cls)
        if diag["abstained"]:
            abstained += 1
        expected_step = run["failing_step"]
        if diag["failing_step"] == expected_step:
            correct_step += 1
        if truth == "healthy":
            healthy += 1
            prop = propose(diag, run)
            if any(p["action"] == "escalate_to_human" for p in prop["proposals"]):
                escalated_healthy += 1
        elif cls["failure_type"] == truth:
            prop = propose(diag, run)
            first = prop["proposals"][0]["action"] if prop["proposals"] else None
            if first == EXPECTED_FIRST_FIX.get(truth):
                correct_fix += 1
    failed = [r for r in runs if r["failure_type"] != "healthy"]
    return {
        "n": n,
        "classification_accuracy": round(correct_class / n, 4),
        "root_cause_accuracy": round(correct_step / n, 4),
        "correct_fix_rate": round(correct_fix / len(failed), 4) if failed else 0.0,
        "false_escalation_rate": round(escalated_healthy / healthy, 4) if healthy else 0.0,
        "abstention_rate": round(abstained / n, 4),
    }


def evaluate(seed: int = 42) -> dict:
    golden = build_golden(seed=seed)
    return {
        "golden_set": "30 incidents, 5 per failure type + 5 healthy, seed 42",
        "opspilot": _score(golden, classify),
        "baseline_first_error_only": _score(golden, baseline_classify),
    }


def save_summary(summary: dict, path: str) -> None:
    with open(path, "w") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
