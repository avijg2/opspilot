"""Demo: one incident end to end — detect, diagnose, propose, approve, execute."""

from opspilot.data_gen import generate_run
from opspilot.detector import classify
from opspilot.diagnoser import diagnose
from opspilot.fixer import execute, propose
from opspilot.reviewer import ReviewQueue
import random

rng = random.Random(42)
run = generate_run(rng, 0, "data_issue")
cls = classify(run)
diag = diagnose(run, cls)
prop = propose(diag, run)
print(f"Run {run['run_id']} ({run['pipeline']}): {cls['failure_type']} (confidence {cls['confidence']})")
print(f"Failing step: {diag['failing_step']} — {diag['root_cause']}")
print("Citations:")
for c in diag["citations"]:
    print(f"  - {c}")
print(f"Bad rows: {len(run['bad_rows'])} (sample: {diag['bad_rows_sample']})")
print("Proposed fix:")
for p in prop["proposals"]:
    print(f"  - {p['action']} {p['params']} — dry run: {p['dry_run']['would_change']}")

queue = ReviewQueue()
incident = queue.add(run, diag, prop)
print(f"Incident status: {incident['status']}")
try:
    execute(prop["proposals"][0]["action"], prop["proposals"][0]["params"], run, approved=False)
except PermissionError as e:
    print(f"Unapproved execution refused, as designed: {e}")
queue.approve(run["run_id"], note="Quarantine looks right; rerun after.")
first = prop["proposals"][0]
result = execute(first["action"], first["params"], run, approved=True)
done = queue.record_execution(run["run_id"], result)
print(f"After approval: {done['status']} — {done['execution']['verification']}")
print(f"Postmortem: {done['postmortem']}")
