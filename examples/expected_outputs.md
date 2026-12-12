# Expected outputs for the example incident

Run `python scripts/demo.py` to reproduce these.

## run_0000 — data issue in billing_sync

- Classification: `data_issue`, confidence 0.90, failing step `validate`.
- Root cause: bad rows reached validation (27 rows failed checks).
- Citations: `ERROR validate: Null customer_id in 27 rows` and
  `ERROR validate: Negative amount in 27 rows; first bad row row_1000`.
- Proposed fix: `quarantine_rows` (27 rows) then `rerun_from_step`
  (from `validate`), each with a dry-run preview.
- Incident starts `pending`. Executing before approval is refused
  (`PermissionError` in code, 403 from the API).
- After approval: `executed`, verification "rerun green (simulated)",
  and a postmortem recording what broke, what was done, and verification.
