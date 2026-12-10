"""Full evaluation — writes RESULTS.md and data/eval_summary.json."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opspilot.evals import evaluate, save_summary

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    summary = evaluate()
    save_summary(summary, str(ROOT / "data" / "eval_summary.json"))
    op = summary["opspilot"]
    base = summary["baseline_first_error_only"]
    results = f"""# RESULTS

Measured by `scripts/run_eval.py` on synthetic pipeline runs only (seed 42).
Golden set: {summary["golden_set"]}. Full numbers in `data/eval_summary.json`.

| Metric | OpsPilot | Baseline (first ERROR line only) |
|---|---:|---:|
| Classification accuracy | {op["classification_accuracy"]:.4f} | {base["classification_accuracy"]:.4f} |
| Root-cause (failing step) accuracy | {op["root_cause_accuracy"]:.4f} | {base["root_cause_accuracy"]:.4f} |
| Correct-fix rate | {op["correct_fix_rate"]:.4f} | {base["correct_fix_rate"]:.4f} |
| False-escalation rate (healthy runs) | {op["false_escalation_rate"]:.4f} | {base["false_escalation_rate"]:.4f} |
| Abstention rate | {op["abstention_rate"]:.4f} | {base["abstention_rate"]:.4f} |

## What the numbers mean

- The detector is perfect on this synthetic set because every failure type
  has a distinct log signature by construction — real logs are messier, and
  real accuracy would be lower. The honest signal is the *gap* to the
  baseline, not the absolute 1.0000.
- The baseline confuses upstream outages with plain timeouts (both say
  "timed out") and misses schema drift entirely, which is exactly the kind
  of first-error grep triage OpsPilot replaces.
- Root-cause accuracy is 1.0000 for both: ERROR logs only ever appear on
  the failing step by construction, so step identification is trivial on
  this synthetic set and is not a discriminating metric. Classification
  and correct-fix rate are the ones that separate the two systems.
- No healthy run is escalated and nothing is executed without approval:
  the approval gate is tested, not just asserted — see
  `tests/test_reviewer.py` and `tests/test_api.py`.
- Code-bug incidents are always escalated to a human: there is no safe
  automated fix for a code bug, and proposing one would be dishonest.

## Limitations

- **All data is synthetic.** Log phrasing, failure mix and bad-row counts
  were chosen for this lab; real pipelines fail in more ways.
- **Execution is simulated.** `fixer.execute` records a simulated green
  rerun; it does not run a real pipeline.
- The optional LLM layer from the outline is not implemented: the
  deterministic detector / diagnoser / proposer is the whole system, so
  every claim can be traced to a log line or a row ID.
"""
    (ROOT / "RESULTS.md").write_text(results)
    print(results)
