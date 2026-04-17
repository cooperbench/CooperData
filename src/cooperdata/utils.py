"""Shared utilities for CooperData."""
from __future__ import annotations

import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

console = Console()
logger = logging.getLogger(__name__)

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
    """Clean model name for use in directory/experiment names."""
    if "/" in model:
        model = model.split("/")[-1]
    model = re.sub(r"-(preview|latest|turbo)$", "", model)
    model = re.sub(r"[^a-zA-Z0-9]+", "-", model)
    return model.strip("-").lower()


# ---------------------------------------------------------------------------
# Repo config resolution — derive everything else from --repo
# ---------------------------------------------------------------------------

@dataclass
class RepoConfig:
    """Resolved per-repo settings used by the pipeline.

    All fields are derived from the ``owner/repo`` slug plus (optionally)
    the SWE-smith profile for that repo.
    """

    repo: str                   # "spf13/cobra"
    repo_name: str              # "cobra_task"
    repo_url: str               # "https://github.com/spf13/cobra.git"
    runner_type: str            # "python" | "go" | "js" | "rust"
    install_cmd: str            # exec'd once per task in stage 3 (may be "")
    swesmith_image: str | None  # "jyangballin/swesmith.x86_64...."


def _default_repo_name(repo: str) -> str:
    """Owner/repo -> repo_name.  ``gin-gonic/gin`` -> ``gin_task``."""
    last = repo.split("/")[-1]
    # hyphen → underscore so the dataset dir is a valid Python identifier-ish
    return last.replace("-", "_") + "_task"


def _default_repo_url(repo: str) -> str:
    return f"https://github.com/{repo}.git"


_REGISTRY_CACHE = None
_PROFILE_CACHE: dict[str, object] = {}


def load_swesmith_registry():
    """Return swesmith.profiles.registry or None if unavailable.  Cached."""
    global _REGISTRY_CACHE
    if _REGISTRY_CACHE is not None:
        return _REGISTRY_CACHE
    try:
        for candidate in [
            "/home/arpan/SWE-smith",
            os.environ.get("SWESMITH_PATH", ""),
        ]:
            if candidate and candidate not in sys.path and Path(candidate).exists():
                sys.path.insert(0, candidate)
        from swesmith.profiles import registry  # type: ignore
        _REGISTRY_CACHE = registry
        return registry
    except Exception as e:
        logger.debug("swesmith registry unavailable: %s", e)
        _REGISTRY_CACHE = False  # sentinel: tried and failed
        return None


def find_swesmith_profile(*, repo: str | None = None, repo_name: str | None = None):
    """Look up the SWE-smith profile, keyed by either ``owner/repo`` slug or
    our internal ``repo_name`` (e.g. ``cobra_task``).  Result is cached.

    Returns the profile instance or None if no match is found.
    """
    key = repo or repo_name or ""
    if key in _PROFILE_CACHE:
        return _PROFILE_CACHE[key]

    registry = load_swesmith_registry()
    if registry is None:
        _PROFILE_CACHE[key] = None
        return None

    if repo:
        owner, _, name = repo.partition("/")
        prefix = f"{owner}__{name}."
        for k in registry.keys():
            if k.startswith(prefix) and not k.startswith("swesmith/"):
                try:
                    profile = registry.get(k)
                    _PROFILE_CACHE[key] = profile
                    return profile
                except Exception:
                    pass
    elif repo_name:
        # repo_name -> profile by matching the profile's own `repo` attribute
        stem = repo_name.removesuffix("_task").replace("_", "-")
        for k in registry.keys():
            if k.startswith("swesmith/"):
                continue
            owner_repo, _, _ = k.partition(".")
            if "__" not in owner_repo:
                continue
            _, _, repo_short = owner_repo.partition("__")
            if repo_short == stem:
                try:
                    profile = registry.get(k)
                    _PROFILE_CACHE[key] = profile
                    return profile
                except Exception:
                    pass

    _PROFILE_CACHE[key] = None
    return None


def _runner_type_from_profile(profile) -> str:
    """Infer runner kind from the profile's class hierarchy."""
    # Late import: cooperdata.eval.languages imports from this module via
    # runner_type_for_repo elsewhere, so keep the reverse dep lazy.
    from cooperdata.eval.languages import runner_type_from_profile
    return runner_type_from_profile(profile)


def runner_type_for_repo(*, repo: str | None = None, repo_name: str | None = None) -> str:
    """Resolve runner kind for a repo.

    Raises :class:`LookupError` if no SWE-smith profile is found — we refuse
    to silently fall back and run the wrong test framework.
    """
    profile = find_swesmith_profile(repo=repo, repo_name=repo_name)
    if profile is None:
        raise LookupError(
            f"No SWE-smith profile for {repo or repo_name}. "
            "Add the repo to SWE-smith or pass --runner-type explicitly."
        )
    return _runner_type_from_profile(profile)


def test_cmd_for_repo(*, repo: str | None = None, repo_name: str | None = None) -> str:
    """The exact test command for a repo, from its SWE-smith profile."""
    profile = find_swesmith_profile(repo=repo, repo_name=repo_name)
    if profile is None:
        raise LookupError(
            f"No SWE-smith profile for {repo or repo_name}. Cannot resolve test_cmd."
        )
    cmd = getattr(profile, "test_cmd", None)
    if not cmd:
        raise LookupError(f"SWE-smith profile for {repo or repo_name} has no test_cmd.")
    return cmd


def resolve_repo_config(
    repo: str,
    *,
    repo_name: str | None = None,
    repo_url: str | None = None,
    install_cmd: str | None = None,
    swesmith_image: str | None = None,
) -> RepoConfig:
    """Resolve all per-repo settings from a single ``owner/repo`` slug.

    Explicit overrides (non-None args) win; anything else is derived from the
    SWE-smith profile for that repo, falling back to sensible defaults.
    """
    profile = find_swesmith_profile(repo=repo)

    resolved_name = repo_name or _default_repo_name(repo)
    resolved_url = repo_url or _default_repo_url(repo)

    if profile is None:
        raise LookupError(
            f"No SWE-smith profile for {repo}. "
            "Add a profile to SWE-smith or pass --swesmith-image/--runner-type explicitly."
        )

    runner_type = _runner_type_from_profile(profile)
    # Always take install_cmds from the SWE-smith profile when the caller
    # didn't pass one explicitly.  No language-level fallback — if the
    # profile says "no install needed" (install_cmds=None), we honour that.
    if install_cmd is None:
        profile_icmd = getattr(profile, "install_cmds", None)
        install_cmd = " && ".join(profile_icmd) if profile_icmd else ""

    if swesmith_image is None:
        # Profile's repo_name is "owner__repo.hash"; the published docker
        # image uses "owner_1776_repo.hash".
        mirror = (getattr(profile, "mirror_name", None)
                  or getattr(profile, "repo_name", None))
        if mirror:
            key = mirror.removeprefix("swesmith/")
            owner_repo, _, sha = key.partition(".")
            if "__" in owner_repo and sha:
                owner, _, repo_short = owner_repo.partition("__")
                swesmith_image = (
                    f"jyangballin/swesmith.x86_64.{owner}_1776_{repo_short}.{sha}"
                )

    return RepoConfig(
        repo=repo,
        repo_name=resolved_name,
        repo_url=resolved_url,
        runner_type=runner_type,
        install_cmd=install_cmd or "",
        swesmith_image=swesmith_image,
    )


__all__ = [
    "console",
    "REGISTRY",
    "IMAGE_PREFIX",
    "DEFAULT_DATASET_DIR",
    "RepoConfig",
    "get_image_name",
    "get_base_image_name",
    "clean_model_name",
    "resolve_repo_config",
    "load_swesmith_registry",
    "find_swesmith_profile",
    "runner_type_for_repo",
    "test_cmd_for_repo",
]
