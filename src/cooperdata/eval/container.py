"""Shared helpers for working with per-task Docker containers.

Used by the live pipeline (controller's combined-patch generation) and the
offline verification/backfill scripts.  One copy, one source of truth.
"""
from __future__ import annotations

import base64
import logging
import subprocess

logger = logging.getLogger(__name__)


def start_container(image: str, timeout: int = 120) -> str | None:
    """Start a detached ``--rm`` container with a long-running command.

    Returns the container ID, or ``None`` if docker failed to start it
    (typically due to contention or an unpullable image).  Caller is
    responsible for calling :func:`stop_container` when done.
    """
    r = subprocess.run(
        [
            "docker", "run", "-d", "--rm",
            "--entrypoint", "/bin/bash",
            image, "-c", "sleep infinity",
        ],
        capture_output=True, text=True, timeout=timeout,
    )
    if r.returncode != 0:
        logger.warning("docker run failed for %s: %s", image, r.stderr[:300])
        return None
    return r.stdout.strip()


def stop_container(container_id: str) -> None:
    """Force-remove the container.  Never raises."""
    try:
        subprocess.run(
            ["docker", "rm", "-f", container_id],
            capture_output=True, timeout=60,
        )
    except Exception:
        pass


def exec_in_container(
    container_id: str,
    command: str,
    timeout: int = 600,
) -> subprocess.CompletedProcess:
    """Run a bash command inside the container and capture stdout/stderr."""
    return subprocess.run(
        ["docker", "exec", container_id, "bash", "-c", command],
        capture_output=True, text=True, timeout=timeout,
    )


def write_file_to_container(
    container_id: str,
    path: str,
    content: str,
    timeout: int = 60,
) -> None:
    """Base64-write *content* to *path* inside the container.

    Creates parent directories automatically.  Raises :class:`RuntimeError`
    on failure so callers see it immediately instead of failing on the next
    exec.
    """
    encoded = base64.b64encode(content.encode()).decode()
    r = exec_in_container(
        container_id,
        f"mkdir -p $(dirname {path}) && echo '{encoded}' | base64 -d > {path}",
        timeout=timeout,
    )
    if r.returncode != 0:
        raise RuntimeError(f"write_file_to_container({path}) failed: {r.stderr[:200]}")


def copy_file_from_container(
    container_id: str,
    path: str,
    timeout: int = 60,
) -> str | None:
    """Read *path* from the container and return its contents as a string.

    Returns ``None`` if the file does not exist or cannot be read.
    """
    r = exec_in_container(container_id, f"cat {path}", timeout=timeout)
    if r.returncode != 0:
        return None
    return r.stdout


__all__ = [
    "start_container",
    "stop_container",
    "exec_in_container",
    "write_file_to_container",
    "copy_file_from_container",
]
