"""Ingest converters that reshape recorded sources into the coop format.

Unlike :mod:`cooperdata.cooperation.tasks` (live :class:`TaskHarness`
plug-ins you can *generate* and *roll out*), the modules here read
already-recorded sessions and emit format-identical
:class:`~cooperdata.cooperation.task.CoopTask` +
:class:`~cooperdata.cooperation.trajectory.Trajectory` artifacts. There
is no live rollout — the trajectory already happened.

Current converters:
  * :mod:`cooperdata.cooperation.ingest.convert_swechat` — SWE-chat
    (real human↔AI coding sessions) → 2-agent coop trajectories.
"""
