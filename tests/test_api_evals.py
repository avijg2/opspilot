from fastapi.testclient import TestClient

from opspilot.api import app
from opspilot.evals import evaluate

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["incidents"] == 30


def test_list_incidents():
    r = client.get("/incidents")
    assert r.status_code == 200
    assert len(r.json()) == 30


def test_execute_without_approval_returns_403():
    incidents = client.get("/incidents").json()
    run_id = incidents[0]["run_id"]
    r = client.post(f"/incidents/{run_id}/execute")
    assert r.status_code == 403


def test_approve_then_execute_flow():
    incidents = client.get("/incidents").json()
    # pick a data_issue incident so there is a real fix to execute
    target = next(i for i in incidents if i["diagnosis"]["failure_type"] == "data_issue")
    run_id = target["run_id"]
    r = client.post(f"/incidents/{run_id}/approve", json={"note": "ok"})
    assert r.status_code == 200
    assert r.json()["status"] == "approved"
    r = client.post(f"/incidents/{run_id}/execute")
    assert r.status_code == 200
    assert r.json()["status"] == "executed"
    assert r.json()["postmortem"]["what_was_done"] == "quarantine_rows"


def test_unknown_incident_returns_404():
    assert client.get("/incidents/run_9999").status_code == 404


def test_metrics_beat_baseline():
    summary = evaluate()
    assert summary["opspilot"]["classification_accuracy"] == 1.0
    assert summary["opspilot"]["root_cause_accuracy"] == 1.0
    assert summary["opspilot"]["correct_fix_rate"] == 1.0
    assert summary["opspilot"]["false_escalation_rate"] == 0.0
    assert summary["baseline_first_error_only"]["classification_accuracy"] < 1.0
    assert summary["opspilot"]["classification_accuracy"] > summary["baseline_first_error_only"]["classification_accuracy"]


def test_metrics_endpoint_matches_evaluate():
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.json()["opspilot"]["classification_accuracy"] == evaluate()["opspilot"]["classification_accuracy"]
