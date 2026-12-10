"""Generate the synthetic dataset: 120 pipeline runs, seed 42."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opspilot.data_gen import generate_runs

if __name__ == "__main__":
    runs = generate_runs(120, seed=42)
    out = Path(__file__).resolve().parents[1] / "data" / "pipeline_runs.json"
    out.write_text(json.dumps(runs, indent=2))
    print(f"Wrote {len(runs)} runs to {out}")
