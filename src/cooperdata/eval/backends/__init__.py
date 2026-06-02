"""Docker sandbox backend for patch validation."""

from cooperdata.eval.backends.base import EvalBackend, ExecResult, Sandbox
from cooperdata.eval.backends.docker import DockerBackend

__all__ = ["EvalBackend", "Sandbox", "ExecResult", "DockerBackend", "get_backend"]


def get_backend(name: str = "docker") -> EvalBackend:
    if name != "docker":
        raise ValueError(f"Only 'docker' backend is supported, got: '{name}'")
    return DockerBackend()
