"""Validate stage: verify tests pass and conflicts exist.

``baselines.py`` layers agent-run (pass@N) validation on top, called
from stage 6 of the pipeline.
"""

from cooperdata.generation.validate.baselines import (
    TaskBaseline,
    TrialResult,
    validate_task,
)
from cooperdata.generation.validate.validator import check_conflicts_in_sandbox, run_tests_in_sandbox
from cooperdata.generation.validate.verify import verify_candidate

__all__ = [
    "check_conflicts_in_sandbox",
    "run_tests_in_sandbox",
    "verify_candidate",
    "TaskBaseline",
    "TrialResult",
    "validate_task",
]
