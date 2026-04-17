"""Dispatch shim over :mod:`cooperdata.eval.languages`.

``runner.sh`` text lives in the per-language modules under
``cooperdata.eval.languages``.  This file exposes:

* ``runner_for(repo_name)`` — runner.sh for a repo (profile-driven lookup).
* ``install_runner(container_id, repo_name)`` — overwrite the runner baked
  into a live container (used by the verification flow so older images
  pick up runner changes without a rebuild).
"""
from __future__ import annotations

import base64

from cooperdata.eval.container import exec_in_container
from cooperdata.eval.languages import RUNNERS_BY_TYPE
from cooperdata.utils import runner_type_for_repo


def runner_type_for(repo_name: str) -> str:
    """Runner kind (``python``/``go``/``js``/``rust``) for a repo_name."""
    return runner_type_for_repo(repo_name=repo_name)


def runner_for(repo_name: str) -> str:
    """Runner.sh text suitable for a given repo_name."""
    return RUNNERS_BY_TYPE[runner_type_for(repo_name)]


def install_runner(container_id: str, repo_name: str) -> None:
    """Overwrite ``/usr/local/bin/runner.sh`` inside a live container."""
    runner = runner_for(repo_name)
    encoded = base64.b64encode(runner.encode()).decode()
    r = exec_in_container(
        container_id,
        f"echo '{encoded}' | base64 -d > /usr/local/bin/runner.sh "
        f"&& chmod +x /usr/local/bin/runner.sh",
        timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(f"install_runner failed: {r.stderr[:200]}")


__all__ = ["RUNNERS_BY_TYPE", "runner_type_for", "runner_for", "install_runner"]
