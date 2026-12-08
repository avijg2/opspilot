"""FastAPI review service: the triage queue as an API.

GET  /health
GET  /incidents                 — all incidents in the queue
GET  /incidents/{run_id}        — one incident
POST /incidents/{run_id}/approve
POST /incidents/{run_id}/reject
POST /incidents/{run_id}/execute — only after approval; refuses otherwise
GET  /metrics                   — eval summary on the golden set
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .data_gen import build_golden
from .detector import classify
from .diagnoser import diagnose
from .evals import evaluate
from .fixer import execute, propose
from .reviewer import ReviewQueue

app = FastAPI(title="OpsPilot", version="0.1.0")
queue = ReviewQueue()
_RUNS = {r["run_id"]: r for r in build_golden()}

for run in _RUNS.values():
    cls = classify(run)
    diag = diagnose(run, cls)
    queue.add(run, diag, propose(diag, run))


class Decision(BaseModel):
    note: str = ""


@app.get("/health")
def health():
    return {"status": "ok", "pending": len(queue.pending()), "incidents": len(_RUNS)}


@app.get("/incidents")
def list_incidents():
    return list(queue._incidents.values())


@app.get("/incidents/{run_id}")
def get_incident(run_id: str):
    incident = queue.get(run_id)
    if incident is None:
        raise HTTPException(404, f"No incident for run {run_id}")
    return incident


@app.post("/incidents/{run_id}/approve")
def approve_incident(run_id: str, body: Decision):
    try:
        return queue.approve(run_id, body.note)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))


@app.post("/incidents/{run_id}/reject")
def reject_incident(run_id: str, body: Decision):
    try:
        return queue.reject(run_id, body.note)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))


@app.post("/incidents/{run_id}/execute")
def execute_incident(run_id: str):
    incident = queue.get(run_id)
    if incident is None:
        raise HTTPException(404, f"No incident for run {run_id}")
    if incident["status"] != "approved":
        raise HTTPException(403, "Fix was not approved by a human; refusing to execute")
    proposals = incident["proposal"]["proposals"]
    if not proposals:
        raise HTTPException(400, "No fix proposed for this incident")
    first = proposals[0]
    run = _RUNS[run_id]
    result = execute(first["action"], first["params"], run, approved=True)
    return queue.record_execution(run_id, result)


@app.get("/metrics")
def metrics():
    return evaluate()
