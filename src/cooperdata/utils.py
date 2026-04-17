"""Shared utilities for CooperData."""

import os
import re

from rich.console import Console

console = Console()

REGISTRY = os.environ.get("COOPERDATA_REGISTRY", "akhatua2")
IMAGE_PREFIX = "cooperdata"

# Where the pipeline writes new tasks.  A manual review step promotes verified
# tasks from here into ``dataset/`` via a PR.
DEFAULT_DATASET_DIR = "dataset_unverified"


def get_image_name(repo_name: str, task_id: int) -> str:
    """Generate Docker Hub image name for a task."""
    repo_clean = repo_name.replace("_task", "").replace("_", "-")
    return f"{REGISTRY}/{IMAGE_PREFIX}-{repo_clean}:task{task_id}"


def get_base_image_name(repo_name: str, *, registry: str | None = None) -> str:
    """Generate Docker Hub image name for a per-repo base image."""
    reg = registry or REGISTRY
    repo_clean = repo_name.replace("_task", "").replace("_", "-")
    return f"{reg}/{IMAGE_PREFIX}-{repo_clean}:base"


def clean_model_name(model: str) -> str:
    """Clean model name for use in directory/experiment names.

    Examples:
        vertex_ai/gemini-3-flash-preview -> gemini-3-flash
        gpt-5.2 -> gpt-5-2
    """
    if "/" in model:
        model = model.split("/")[-1]
    model = re.sub(r"-(preview|latest|turbo)$", "", model)
    model = re.sub(r"[^a-zA-Z0-9]+", "-", model)
    return model.strip("-").lower()


__all__ = [
    "console",
    "REGISTRY",
    "IMAGE_PREFIX",
    "get_image_name",
    "get_base_image_name",
    "clean_model_name",
]
