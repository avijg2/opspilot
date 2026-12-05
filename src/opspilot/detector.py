"""Failure detection: rule-based classification of a pipeline run.

Reads step statuses and log lines only. Order matters: upstream-outage
logs contain the word "timed out", so upstream is checked before timeout.
A run with no failed step is healthy. A failed step with no recognisable
signature is "unknown" — the detector abstains and escalates instead of
guessing, which is the correct behaviour for an on-call copilot.
"""

from __future__ import annotations

# (failure_type, keywords) — checked in order; first match wins.
_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("schema_drift", ("column", "schema version", "unexpected type")),
    ("upstream_outage", ("upstream", "http 503", "connection refused")),
    ("code_bug", ("keyerror", "typeerror", "indexerror", "attributeerror")),
    ("timeout", ("timeout", "timed out", "deadline exceeded", "exceeded 600s")),
    ("data_issue", ("null customer_id", "negative amount", "duplicate order_id")),
]


def failing_step(run: dict) -> str | None:
    for step in run.get("steps", []):
        if step.get("status") == "failed":
            return step["name"]
    return None


def classify(run: dict) -> dict:
    """Return {failure_type, confidence, evidence} for one run."""
    step = failing_step(run)
    if step is None:
        return {"failure_type": "healthy", "confidence": 0.95, "evidence": []}
    error_text = " ".join(
        log["message"].lower()
        for log in run.get("logs", [])
        if log.get("level") == "ERROR"
    )
    for failure_type, keywords in _PATTERNS:
        hits = [k for k in keywords if k in error_text]
        if hits:
            return {
                "failure_type": failure_type,
                "confidence": 0.90,
                "evidence": hits,
            }
    # Failed step, no recognisable signature: abstain, escalate.
    return {"failure_type": "unknown", "confidence": 0.30, "evidence": [step]}


def baseline_classify(run: dict) -> dict:
    """Naive baseline for evals: only the first ERROR line, no step context.

    This is what a grep-the-first-error triager would do. It is expected to
    confuse upstream timeouts with plain timeouts and to miss schema drift
    phrased as a version change.
    """
    errors = [log for log in run.get("logs", []) if log.get("level") == "ERROR"]
    if not errors:
        return {"failure_type": "healthy", "confidence": 0.9, "evidence": []}
    first = errors[0]["message"].lower()
    if "timed out" in first or "timeout" in first:
        return {"failure_type": "timeout", "confidence": 0.6, "evidence": ["first-error"]}
    if "null" in first or "negative" in first or "duplicate" in first:
        return {"failure_type": "data_issue", "confidence": 0.6, "evidence": ["first-error"]}
    if "keyerror" in first or "typeerror" in first or "indexerror" in first:
        return {"failure_type": "code_bug", "confidence": 0.6, "evidence": ["first-error"]}
    return {"failure_type": "unknown", "confidence": 0.3, "evidence": ["first-error"]}
