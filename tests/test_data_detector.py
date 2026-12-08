import random

from opspilot.data_gen import build_golden, generate_run, generate_runs
from opspilot.detector import baseline_classify, classify


def _run(failure_type):
    return generate_run(random.Random(7), 0, failure_type)


def test_generate_runs_is_deterministic():
    assert generate_runs(20, seed=42) == generate_runs(20, seed=42)
    assert generate_runs(20, seed=42) != generate_runs(20, seed=43)


def test_generate_runs_mix_includes_healthy_and_failures():
    runs = generate_runs(120, seed=42)
    types = {r["failure_type"] for r in runs}
    assert "healthy" in types
    assert len(types) >= 5


def test_golden_set_is_balanced():
    golden = build_golden()
    assert len(golden) == 30
    from collections import Counter
    counts = Counter(r["failure_type"] for r in golden)
    assert counts["healthy"] == 5
    assert all(counts[t] == 5 for t in ["data_issue", "schema_drift", "upstream_outage", "code_bug", "timeout"])


def test_data_issue_run_has_bad_rows_and_failing_validate():
    run = _run("data_issue")
    assert run["failing_step"] == "validate"
    assert 20 <= len(run["bad_rows"]) <= 60


def test_detector_classifies_each_failure_type():
    for failure_type in ["data_issue", "schema_drift", "upstream_outage", "code_bug", "timeout"]:
        assert classify(_run(failure_type))["failure_type"] == failure_type


def test_detector_healthy():
    run = _run(None)
    # forced healthy: generate with explicit None failure by hand
    healthy = generate_run(random.Random(1), 0, None)
    # generate_run with None picks randomly; instead build a healthy run directly
    run2 = _run("data_issue")
    run2["failure_type"] = "healthy"
    run2["failing_step"] = None
    run2["steps"] = [{"name": s, "status": "ok", "duration_s": 10} for s in ["extract", "validate", "transform", "load", "dq_check"]]
    run2["logs"] = [log for log in run2["logs"] if log["level"] != "ERROR"]
    assert classify(run2)["failure_type"] == "healthy"


def test_detector_abstains_on_unknown_signature():
    run = _run("data_issue")
    for log in run["logs"]:
        if log["level"] == "ERROR":
            log["message"] = "ERROR validate: something completely unrecognised happened"
    result = classify(run)
    assert result["failure_type"] == "unknown"
    assert result["confidence"] < 0.5


def test_detector_distinguishes_upstream_from_timeout():
    assert classify(_run("upstream_outage"))["failure_type"] == "upstream_outage"
    assert classify(_run("timeout"))["failure_type"] == "timeout"


def test_baseline_confuses_upstream_with_timeout():
    assert baseline_classify(_run("upstream_outage"))["failure_type"] == "timeout"
    assert baseline_classify(_run("schema_drift"))["failure_type"] == "unknown"
