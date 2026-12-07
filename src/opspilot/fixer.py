"""Fix proposer: concrete, checkable actions from a fixed allowlist.

The LLM (or, here, the deterministic proposer) can only propose actions in
ALLOWED_ACTIONS, and every proposal carries a dry-run preview so a human
can see exactly what would happen before approving. Execution is a separate
step and refuses to run unless the proposal was approved.
"""

from __future__ import annotations

ALLOWED_ACTIONS = {
    "quarantine_rows",
    "rerun_from_step",
    "rollback_config",
    "restart_step",
    "escalate_to_human",
}

# First action is the primary fix; later actions are the follow-through.
FIX_MAP: dict[str, list[dict]] = {
    "data_issue": [
        {"action": "quarantine_rows", "params": {"reason": "null / negative / duplicate values"}},
        {"action": "rerun_from_step", "params": {"step": "validate"}},
    ],
    "schema_drift": [
        {"action": "rollback_config", "params": {"target": "schema v12"}},
        {"action": "rerun_from_step", "params": {"step": "extract"}},
    ],
    "upstream_outage": [
        {"action": "rerun_from_step", "params": {"step": "extract", "backoff_s": 300}},
    ],
    "code_bug": [
        {"action": "escalate_to_human", "params": {"reason": "code fix needs a developer"}},
    ],
    "timeout": [
        {"action": "rerun_from_step", "params": {"step": "load", "timeout_s": 1800}},
    ],
    "unknown": [
        {"action": "escalate_to_human", "params": {"reason": "unrecognised failure; human triage needed"}},
    ],
    "healthy": [],
}


def propose(diagnosis: dict, run: dict) -> dict:
    """Propose fixes for a diagnosis, with a dry-run preview for each."""
    failure_type = diagnosis.get("failure_type", "unknown")
    if diagnosis.get("abstained"):
        actions = FIX_MAP["unknown"]
    else:
        actions = FIX_MAP.get(failure_type, FIX_MAP["unknown"])
    proposals = []
    for spec in actions:
        action = spec["action"]
        proposals.append({
            "action": action,
            "params": dict(spec["params"]),
            "dry_run": dry_run(action, spec["params"], run, diagnosis),
        })
    return {
        "run_id": diagnosis.get("run_id"),
        "failure_type": failure_type,
        "proposals": proposals,
        "requires_approval": True,
    }


def dry_run(action: str, params: dict, run: dict, diagnosis: dict) -> dict:
    """Preview what an action would do. Nothing is executed here."""
    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"Action {action!r} is not on the allowlist")
    if action == "quarantine_rows":
        return {
            "would_quarantine_rows": len(run.get("bad_rows", [])),
            "sample": list(run.get("bad_rows", []))[:3],
            "would_change": f"Move {len(run.get('bad_rows', []))} bad rows to quarantine; pipeline data unchanged otherwise.",
        }
    if action == "rerun_from_step":
        step = params.get("step", diagnosis.get("failing_step"))
        return {
            "would_rerun_from": step,
            "would_change": f"Rerun pipeline from step '{step}'; earlier steps are reused, not re-executed.",
        }
    if action == "rollback_config":
        return {
            "would_rollback_to": params.get("target"),
            "would_change": f"Restore config to {params.get('target')}; no data is deleted.",
        }
    if action == "restart_step":
        return {
            "would_restart": diagnosis.get("failing_step"),
            "would_change": f"Restart step '{diagnosis.get('failing_step')}' once.",
        }
    return {"would_change": "Route the incident to a human; no automated action."}


def execute(action: str, params: dict, run: dict, *, approved: bool) -> dict:
    """Execute one approved action. Refuses unapproved or non-allowlisted actions.

    Execution is simulated against the synthetic run: a rerun from the
    failing step after the primary fix is recorded as green. This is a
    demo of the approval gate, not a real pipeline runner.
    """
    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"Action {action!r} is not on the allowlist")
    if not approved:
        raise PermissionError("Refusing to execute: fix was not approved by a human")
    return {
        "run_id": run["run_id"],
        "action": action,
        "params": dict(params),
        "status": "executed",
        "verification": "rerun green (simulated)" if action != "escalate_to_human" else "routed to human queue",
    }
