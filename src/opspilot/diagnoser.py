"""Diagnosis: trace a failure to its step and its evidence.

Every claim must cite a log line or a row ID that actually appears in the
run. If there is no ERROR log to cite, the diagnoser abstains and escalates
instead of inventing a root cause.
"""

from __future__ import annotations

from .detector import failing_step


def diagnose(run: dict, classification: dict) -> dict:
    step = failing_step(run)
    error_logs = [
        log for log in run.get("logs", [])
        if log.get("level") == "ERROR" and (step is None or log.get("step") == step)
    ]
    citations = [log["message"] for log in error_logs]
    bad_rows = list(run.get("bad_rows", []))[:5]
    failure_type = classification.get("failure_type", "unknown")

    if step is None:
        return {
            "run_id": run["run_id"],
            "failure_type": "healthy",
            "failing_step": None,
            "root_cause": "No step failed; pipeline completed normally.",
            "citations": [],
            "bad_rows_sample": [],
            "abstained": False,
        }
    if not citations:
        return {
            "run_id": run["run_id"],
            "failure_type": failure_type,
            "failing_step": step,
            "root_cause": "A step failed but no ERROR log was recorded; cause unknown.",
            "citations": [],
            "bad_rows_sample": bad_rows,
            "abstained": True,
        }
    cause = {
        "data_issue": f"Bad rows reached validation: {len(run.get('bad_rows', []))} rows failed checks.",
        "schema_drift": "Source schema changed; the pipeline expected the previous schema.",
        "upstream_outage": "The upstream source was unreachable when the pipeline tried to read it.",
        "code_bug": "The transform raised an exception on a real row.",
        "timeout": "A step exceeded its time budget while writing / waiting.",
        "unknown": "A step failed with an unrecognised error signature.",
    }[failure_type]
    return {
        "run_id": run["run_id"],
        "failure_type": failure_type,
        "failing_step": step,
        "root_cause": cause,
        "citations": citations,
        "bad_rows_sample": bad_rows,
        "abstained": False,
    }
