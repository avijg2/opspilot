"""Human approval queue: the whole point of OpsPilot.

An incident sits in `pending` until a human approves, rejects, or edits the
proposed fix. Only an approved incident can be executed, and execution
writes a postmortem (what broke, what was done, how long it took).
"""

from __future__ import annotations

import time


class ReviewQueue:
    def __init__(self) -> None:
        self._incidents: dict[str, dict] = {}

    def add(self, run: dict, diagnosis: dict, proposal: dict) -> dict:
        incident = {
            "run_id": run["run_id"],
            "pipeline": run["pipeline"],
            "status": "pending",
            "diagnosis": diagnosis,
            "proposal": proposal,
            "created_at": time.time(),
            "decision": None,
            "execution": None,
            "postmortem": None,
        }
        self._incidents[run["run_id"]] = incident
        return incident

    def get(self, run_id: str) -> dict | None:
        return self._incidents.get(run_id)

    def pending(self) -> list[dict]:
        return [i for i in self._incidents.values() if i["status"] == "pending"]

    def approve(self, run_id: str, note: str = "") -> dict:
        incident = self._require(run_id)
        if incident["status"] != "pending":
            raise ValueError(f"Incident {run_id} is {incident['status']}, not pending")
        incident["status"] = "approved"
        incident["decision"] = {"action": "approve", "note": note}
        return incident

    def reject(self, run_id: str, note: str = "") -> dict:
        incident = self._require(run_id)
        if incident["status"] != "pending":
            raise ValueError(f"Incident {run_id} is {incident['status']}, not pending")
        incident["status"] = "rejected"
        incident["decision"] = {"action": "reject", "note": note}
        return incident

    def edit_fix(self, run_id: str, proposals: list[dict]) -> dict:
        """A human edits the proposed fix before approving it."""
        incident = self._require(run_id)
        if incident["status"] != "pending":
            raise ValueError(f"Incident {run_id} is {incident['status']}, not pending")
        incident["proposal"]["proposals"] = proposals
        incident["decision"] = {"action": "edit", "note": "fix edited by reviewer"}
        return incident

    def record_execution(self, run_id: str, execution: dict) -> dict:
        incident = self._require(run_id)
        if incident["status"] != "approved":
            raise PermissionError(f"Incident {run_id} is {incident['status']}; approve it before executing")
        incident["status"] = "executed"
        incident["execution"] = execution
        incident["postmortem"] = {
            "what_broke": incident["diagnosis"]["root_cause"],
            "failing_step": incident["diagnosis"]["failing_step"],
            "what_was_done": execution["action"],
            "verification": execution["verification"],
            "time_to_triage_s": round(time.time() - incident["created_at"], 1),
        }
        return incident

    def _require(self, run_id: str) -> dict:
        incident = self._incidents.get(run_id)
        if incident is None:
            raise KeyError(f"No incident for run {run_id}")
        return incident
