import random

import pytest

from opspilot.data_gen import generate_run
from opspilot.detector import classify
from opspilot.diagnoser import diagnose
from opspilot.fixer import ALLOWED_ACTIONS, dry_run, execute, propose


def _incident(failure_type):
    run = generate_run(random.Random(7), 0, failure_type)
    diag = diagnose(run, classify(run))
    return run, diag


def test_diagnosis_cites_real_log_lines():
    run, diag = _incident("data_issue")
    assert diag["failing_step"] == "validate"
    assert diag["citations"]
    for citation in diag["citations"]:
        assert any(citation == log["message"] for log in run["logs"])
    assert diag["bad_rows_sample"]
    assert not diag["abstained"]


def test_diagnosis_abstains_without_error_logs():
    run, _ = _incident("data_issue")
    run["logs"] = [log for log in run["logs"] if log["level"] != "ERROR"]
    diag = diagnose(run, classify(run))
    assert diag["abstained"] is True
    assert diag["citations"] == []


def test_diagnosis_healthy_has_no_failing_step():
    run = generate_run(random.Random(7), 0, "data_issue")
    run["failure_type"] = "healthy"
    run["failing_step"] = None
    run["steps"] = [{"name": s, "status": "ok", "duration_s": 10} for s in ["extract", "validate", "transform", "load", "dq_check"]]
    run["logs"] = [log for log in run["logs"] if log["level"] != "ERROR"]
    diag = diagnose(run, classify(run))
    assert diag["failing_step"] is None
    assert diag["failure_type"] == "healthy"


@pytest.mark.parametrize("failure_type,first_fix", [
    ("data_issue", "quarantine_rows"),
    ("schema_drift", "rollback_config"),
    ("upstream_outage", "rerun_from_step"),
    ("code_bug", "escalate_to_human"),
    ("timeout", "rerun_from_step"),
])
def test_proposer_first_fix_matches_failure_type(failure_type, first_fix):
    run, diag = _incident(failure_type)
    prop = propose(diag, run)
    assert prop["proposals"][0]["action"] == first_fix
    assert prop["requires_approval"] is True


def test_proposer_only_uses_allowlisted_actions():
    for failure_type in ["data_issue", "schema_drift", "upstream_outage", "code_bug", "timeout"]:
        run, diag = _incident(failure_type)
        for p in propose(diag, run)["proposals"]:
            assert p["action"] in ALLOWED_ACTIONS


def test_dry_run_quarantine_counts_bad_rows():
    run, diag = _incident("data_issue")
    preview = dry_run("quarantine_rows", {}, run, diag)
    assert preview["would_quarantine_rows"] == len(run["bad_rows"])


def test_dry_run_rejects_non_allowlisted_action():
    run, diag = _incident("data_issue")
    with pytest.raises(ValueError):
        dry_run("delete_database", {}, run, diag)


def test_execute_refuses_without_approval():
    run, diag = _incident("data_issue")
    with pytest.raises(PermissionError):
        execute("quarantine_rows", {}, run, approved=False)


def test_execute_refuses_non_allowlisted_action_even_if_approved():
    run, diag = _incident("data_issue")
    with pytest.raises(ValueError):
        execute("delete_database", {}, run, approved=True)


def test_execute_succeeds_when_approved():
    run, diag = _incident("data_issue")
    result = execute("quarantine_rows", {}, run, approved=True)
    assert result["status"] == "executed"
    assert result["verification"]
