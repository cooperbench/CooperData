"""Synthetic trajectory transforms.

The `compress` transform takes a noisy raw trajectory (or coop pair) and
produces a condensed Format B (OpenAI tool-calls) trajectory suitable
for SFT training. Future transforms (expand, repair, add_comm, etc.)
live alongside as sibling modules.

CLI:
    python -m cooperdata.synth_traj.compress <pair_dir>
    python -m cooperdata.synth_traj.batch --workers 20 --limit 50
    python -m cooperdata.synth_traj.evaluate
"""
from .compress import synthesize, build_messages, apply_ops
from .indexer import load_traj, index_traj, render_for_prompt

__all__ = [
    "synthesize",
    "build_messages",
    "apply_ops",
    "load_traj",
    "index_traj",
    "render_for_prompt",
]
