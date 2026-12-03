# OpsPilot

**One sentence:** When a data pipeline fails, OpsPilot finds what broke, drafts the fix, and only runs it after a human approves it.

This is an incident copilot for data pipelines, built as a Forward Deployed Engineer showcase: it walks into a messy operational workflow, triages it, and ships a human-in-the-loop fix — not just a model with good metrics. The demo moment: a pipeline run fails, OpsPilot opens an incident, shows the exact failing step and the bad rows, proposes "quarantine 27 rows with null customer_id and rerun from validation", you click approve, it runs, and the pipeline goes green.

## Architecture

```
synthetic pipeline runs (seed 42)
        │
        ▼
detector (rule-based classification: data issue, schema drift,
          upstream outage, code bug, timeout, healthy, unknown)
        │
        ▼
diagnoser (failing step + cited log lines + bad-row sample;
           abstains when there is no evidence)
        │
        ▼
fix proposer (fixed allowlist only: quarantine_rows,
              rerun_from_step, rollback_config, restart_step,
              escalate_to_human — each with a dry-run preview)
        │
        ▼
human approval queue (pending → approved / rejected / edited)
        │
        ▼
execution — only after approval — + postmortem
        │
        ▼
FastAPI service: /health · /incidents · /incidents/{id}/approve
                 /incidents/{id}/execute · /metrics
```

## How to run

```bash
pip install -r requirements.txt
pip install -e .

# Generate the synthetic dataset (120 runs)
python scripts/generate_data.py

# One incident end to end: detect, diagnose, propose, approve, execute
python scripts/demo.py

# Full evaluation — writes RESULTS.md and data/eval_summary.json
python scripts/run_eval.py

# API
uvicorn opspilot.api:app --reload
# GET  /health   — service status, pending count
# GET  /incidents — the triage queue (30 golden incidents)
# POST /incidents/{run_id}/approve — approve a proposed fix
# POST /incidents/{run_id}/reject  — reject it
# POST /incidents/{run_id}/execute — refuses with 403 unless approved
# GET  /metrics  — eval summary on the golden set

# Tests (install first if you haven't: pip install -r requirements.txt && pip install -e .)
python -m pytest -q
```

## Results

Measured by `scripts/run_eval.py` on synthetic pipeline runs only (seed 42, 30 golden incidents: 5 per failure type + 5 healthy). Full numbers in [RESULTS.md](RESULTS.md).

| Metric | OpsPilot | Baseline (first ERROR line only) |
|---|---:|---:|
| Classification accuracy | 1.0000 | 0.6667 |
| Root-cause (failing step) accuracy | 1.0000 | 1.0000 |
| Correct-fix rate | 1.0000 | 0.6000 |
| False-escalation rate (healthy runs) | 0.0000 | 0.0000 |

The 1.0000s are a synthetic-data artefact: every failure type has a distinct log signature by construction. The honest signal is the gap to the baseline, which confuses upstream outages with plain timeouts and misses schema drift entirely. Root-cause accuracy is 1.0000 for both because ERROR logs only appear on the failing step — it is not a discriminating metric on this set.

## Guardrails — the point of the project

- **No fix runs without approval.** `fixer.execute` raises `PermissionError` unless approved, the API returns 403, and the queue refuses to record an execution for an unapproved incident. All three are tested.
- **Fixed allowlist.** The proposer can only emit `quarantine_rows`, `rerun_from_step`, `rollback_config`, `restart_step`, or `escalate_to_human`. Anything else raises `ValueError`.
- **Every claim cites evidence.** A diagnosis cites the exact log lines and row IDs from the run; with no ERROR log it abstains instead of inventing a cause.
- **Code bugs are always escalated.** There is no safe automated fix for a code bug, and proposing one would be dishonest.
- **Dry-run preview.** Every proposal says what it would change before a human decides.

## Limitations

- **All data is synthetic.** Log phrasing, failure mix and bad-row counts were chosen for this lab; real pipelines fail in more ways, and real accuracy would be lower.
- **Execution is simulated.** `fixer.execute` records a simulated green rerun; it does not run a real pipeline.
- **No LLM layer.** The deterministic detector / diagnoser / proposer is the whole system, by design — every claim can be traced to a log line or a row ID. An optional LLM reviewer on top, with the same guardrails, is the natural next step.

## Project layout

```
src/opspilot/     data_gen, detector, diagnoser, fixer, reviewer,
                  evals, FastAPI app
data/             pipeline_runs.json (120 runs) · eval_summary.json
scripts/          generate_data.py · run_eval.py · demo.py
examples/         sample incident + expected outputs
tests/            pytest suite (data, detector, diagnoser, fixer,
                  reviewer, API, evals) — 37 tests
```
