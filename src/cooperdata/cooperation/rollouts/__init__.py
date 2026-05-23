"""Reusable rollout patterns.

Each pattern is *opt-in*: a harness chooses whether to call one of these
helpers from its ``rollout()`` method, or to implement its own loop
from scratch. Nothing in the shared layer assumes a specific pattern.

Available:

  * :mod:`turn_taking` — two agents alternate JSON tool-call actions
    until the harness's ``done()`` predicate fires or ``max_turns`` is
    reached. Most info-asymmetric puzzles fit this shape.
"""
