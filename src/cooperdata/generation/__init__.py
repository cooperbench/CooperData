"""Task generation package — controller-driven synthesis of benchmark features."""

from cooperdata.generation.generate.controller import ControllerConfig, run_controller
from cooperdata.generation.generate.expand import expand_task
from cooperdata.generation.validate.validator import (
    check_conflicts_in_sandbox,
    run_tests_in_sandbox,
)

__all__ = [
    "ControllerConfig",
    "run_controller",
    "expand_task",
    "check_conflicts_in_sandbox",
    "run_tests_in_sandbox",
]
