"""Sandbox execution backends for validation."""

from cooperdata.eval.sandbox import evaluate_merge, run_patch_test, test_merged, test_solo

__all__ = [
    "test_merged",
    "test_solo",
    "run_patch_test",
    "evaluate_merge",
]
