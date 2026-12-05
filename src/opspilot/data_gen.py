"""Synthetic pipeline runs with known ground truth.

Every run is a small ETL pipeline (extract -> validate -> transform -> load
-> dq_check) with per-step status, log lines and, for data issues, the bad
row IDs. Failure types are the five an on-call data engineer actually sees:

- data_issue: bad rows (nulls, negatives, duplicates) fail validation
- schema_drift: a column is missing / has an unexpected type
- upstream_outage: the source is unreachable (HTTP 503 / connection timeout)
- code_bug: the transform raises (KeyError / TypeError / ...)
- timeout: a step exceeds its time budget

All data is synthetic, seeded, and reproducible. No real pipelines, logs,
companies or people are involved.
"""

from __future__ import annotations

import json
import random

STEPS = ["extract", "validate", "transform", "load", "dq_check"]
PIPELINES = ["customer_ingest", "orders_etl", "billing_sync"]
FAILURE_TYPES = ["data_issue", "schema_drift", "upstream_outage", "code_bug", "timeout"]

# The step each failure type breaks at, and the log lines that betray it.
FAILURE_SPEC = {
    "data_issue": {
        "step": "validate",
        "logs": [
            "ERROR validate: Null customer_id in {n} rows",
            "ERROR validate: Negative amount in {n} rows; first bad row {row}",
            "ERROR validate: Duplicate order_id in {n} rows",
        ],
    },
    "schema_drift": {
        "step": "extract",
        "logs": [
            "ERROR extract: Column 'email' missing from source schema",
            "ERROR extract: Unexpected type for column 'amount': expected float, got string",
            "ERROR extract: Schema version changed: expected v12, got v13",
        ],
    },
    "upstream_outage": {
        "step": "extract",
        "logs": [
            "ERROR extract: Connection timed out to upstream warehouse after 30s",
            "ERROR extract: Upstream returned HTTP 503 Service Unavailable",
            "ERROR extract: Upstream host unreachable: connection refused",
        ],
    },
    "code_bug": {
        "step": "transform",
        "logs": [
            "ERROR transform: KeyError: 'discount' not found in row {row}",
            "ERROR transform: TypeError: unsupported operand for +: 'NoneType' and 'int'",
            "ERROR transform: IndexError: list index out of range at row {row}",
        ],
    },
    "timeout": {
        "step": "load",
        "logs": [
            "ERROR load: Step exceeded 600s timeout while writing batch",
            "ERROR load: Query timed out after 600s on warehouse",
            "ERROR load: Deadline exceeded: load step did not finish in 600s",
        ],
    },
}


def _logs_for(rng: random.Random, failure_type: str | None, bad_rows: list[str]) -> list[dict]:
    """One INFO line per step, plus ERROR lines on the failing step."""
    logs: list[dict] = []
    ts = 0
    for step in STEPS:
        logs.append({"ts": ts, "step": step, "level": "INFO",
                     "message": f"{step}: started"})
        ts += 1
        if failure_type and FAILURE_SPEC[failure_type]["step"] == step:
            n = len(bad_rows) if bad_rows else rng.randint(20, 60)
            for template in FAILURE_SPEC[failure_type]["logs"][:2]:
                row = bad_rows[0] if bad_rows else f"row_{rng.randint(1000, 9999)}"
                logs.append({"ts": ts, "step": step, "level": "ERROR",
                             "message": template.format(n=n, row=row)})
                ts += 1
        logs.append({"ts": ts, "step": step, "level": "INFO",
                     "message": f"{step}: finished"})
        ts += 1
    return logs


def generate_run(rng: random.Random, run_id: int, failure_type: str | None = None) -> dict:
    """One synthetic pipeline run. Pass failure_type to force it, else random.

    Healthy runs are ~40% of the random mix; each failure type ~12%.
    """
    if failure_type == "healthy":
        failure_type = None
    elif failure_type is None:
        failure_type = rng.choices(
            [None, *FAILURE_TYPES],
            weights=[40, 12, 12, 12, 12, 12],
        )[0]
    pipeline = rng.choice(PIPELINES)
    bad_rows: list[str] = []
    if failure_type == "data_issue":
        n_bad = rng.randint(20, 60)
        bad_rows = [f"row_{1000 + i}" for i in range(n_bad)]
    failing_step = FAILURE_SPEC[failure_type]["step"] if failure_type else None
    steps = [
        {"name": s, "status": "failed" if s == failing_step else "ok",
         "duration_s": rng.randint(5, 120)}
        for s in STEPS
    ]
    return {
        "run_id": f"run_{run_id:04d}",
        "pipeline": pipeline,
        "failure_type": failure_type or "healthy",
        "failing_step": failing_step,
        "bad_rows": bad_rows,
        "steps": steps,
        "logs": _logs_for(rng, failure_type, bad_rows),
    }


def generate_runs(n: int = 120, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    return [generate_run(rng, i) for i in range(n)]


def build_golden(n_per_type: int = 5, seed: int = 42) -> list[dict]:
    """Golden incident set for evals: equal numbers of each failure type
    plus the same number of healthy runs. Ground truth is known by construction."""
    rng = random.Random(seed)
    runs: list[dict] = []
    run_id = 0
    for failure_type in [*FAILURE_TYPES, "healthy"]:
        for _ in range(n_per_type):
            runs.append(generate_run(rng, run_id, failure_type))
            run_id += 1
    return runs


def save_runs(runs: list[dict], path: str) -> None:
    with open(path, "w") as f:
        json.dump(runs, f, indent=2)
