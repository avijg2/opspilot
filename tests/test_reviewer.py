import random

import pytest

from opspilot.data_gen import generate_run
from opspilot.detector import classify
from opspilot.diagnoser import diagnose
from opspilot.fixer import execute, propose
from opspilot.reviewer import ReviewQueue


def _queued(failure_type="data_issue"):
    run = generate_run(random.Random(7), 0, failure_type)
    diag = diagnose(run, classify(run))
    queue = ReviewQueue()
    queue.add(run, diag, propose(diag, run))
    return queue, run


def test_new_incident_is_pending():
    queue, run = _queued()
    assert queue.get(run["run_id"])["status"] == "pending"
    assert len(queue.pending()) == 1


def test_approve_then_execute_writes_postmortem():
    queue, run = _queued()
    queue.approve(run["run_id"], note="looks right")
    result = execute("quarantine_rows", {}, run, approved=True)
    done = queue.record_execution(run["run_id"], result)
    assert done["status"] == "executed"
    assert done["postmortem"]["what_broke"]
    assert done["postmortem"]["what_was_done"] == "quarantine_rows"
    assert done["postmortem"]["verification"]


def test_execute_before_approval_is_blocked_by_queue():
    queue, run = _queued()
    result = execute("quarantine_rows", {}, run, approved=True)
    with pytest.raises(PermissionError):
        queue.record_execution(run["run_id"], result)


def test_reject_blocks_execution():
    queue, run = _queued()
    queue.reject(run["run_id"], note="wrong fix")
    assert queue.get(run["run_id"])["status"] == "rejected"
    with pytest.raises(PermissionError):
        queue.record_execution(run["run_id"], {"action": "quarantine_rows", "verification": "x"})


def test_double_approve_is_rejected():
    queue, run = _queued()
    queue.approve(run["run_id"])
    with pytest.raises(ValueError):
        queue.approve(run["run_id"])


def test_human_can_edit_fix_before_approving():
    queue, run = _queued()
    edited = [{"action": "escalate_to_human", "params": {}, "dry_run": {"would_change": "route to human"}}]
    queue.edit_fix(run["run_id"], edited)
    assert queue.get(run["run_id"])["proposal"]["proposals"] == edited
    assert queue.get(run["run_id"])["status"] == "pending"


def test_unknown_run_raises_key_error():
    queue, _ = _queued()
    with pytest.raises(KeyError):
        queue.approve("run_9999")
