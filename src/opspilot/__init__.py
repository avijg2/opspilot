"""OpsPilot: incident copilot for data pipelines.

Finds what broke, drafts the fix, and only runs it after a human approves it.
Deterministic-first: the detector, diagnoser and fix proposer are rules over
synthetic pipeline runs. An LLM is never required and never executes anything.
"""

__version__ = "0.1.0"
