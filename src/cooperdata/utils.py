"""Shared utilities for CooperData."""
from __future__ import annotations

import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import litellm
import tenacity
from rich.console import Console

console = Console()
logger = logging.getLogger(__name__)

REGISTRY = os.environ.get("COOPERDATA_REGISTRY", "akhatua")
IMAGE_PREFIX = "cooperbench"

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
    if not reg:
        raise ValueError("Docker registry must not be empty; set COOPERDATA_REGISTRY or pass --registry")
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
    test_cmd: str               # baked into per-task image's runner.sh


def _default_repo_name(repo: str) -> str:
    """Owner/repo -> repo_name.  ``gin-gonic/gin`` -> ``gin_task``."""
    last = repo.split("/")[-1]
    # hyphen → underscore so the dataset dir is a valid Python identifier-ish
    return last.replace("-", "_") + "_task"


def _default_repo_url(repo: str) -> str:
    return f"https://github.com/{repo}.git"


_REGISTRY_CACHE = None
_PROFILE_CACHE: dict[str, object] = {}
# Pipeline-level overrides for per-repo test_cmd, keyed by repo_name (e.g.
# "axios_task"). Populated by resolve_repo_config when --test-cmd is passed.
# Catches profile-drift: a repo whose SWE-smith profile pins commit X with
# test_cmd Y, but the actual mineable PR window has a different runner (e.g.
# axios: profile says mocha, PR base commits use vitest).
_TEST_CMD_OVERRIDES: dict[str, str] = {}


def _swesmith_image_from_base_label(repo_name: str, *, registry: str | None = None) -> str | None:
    """Read the ``swesmith.source`` label baked into the cooperbench base image.

    Stage 0 (``convert_swesmith base``) labels the base image with the
    SWE-smith image it was built from — including any --swesmith-image
    override or Hub-probe fallback to jyangballin/x86_64. Stage 1+ should
    prefer this label over the profile's default so an override at Stage 0
    propagates to subsequent stages without requiring the user to re-pass
    ``--swesmith-image`` to the pipeline call.

    Returns the labelled image, or None if the base image isn't present
    locally or has no label.
    """
    import subprocess as _subprocess
    base = get_base_image_name(repo_name, registry=registry)
    try:
        r = _subprocess.run(
            ["docker", "inspect", "-f",
             '{{ index .Config.Labels "swesmith.source" }}', base],
            capture_output=True, text=True, check=False, timeout=10,
        )
        if r.returncode == 0:
            label = r.stdout.strip()
            if label and label != "<no value>":
                return label
    except Exception:
        pass
    return None


def load_swesmith_registry():
    """Return swesmith.profiles.registry or None if unavailable.  Cached."""
    global _REGISTRY_CACHE
    if _REGISTRY_CACHE is not None:
        return _REGISTRY_CACHE
    try:
        for candidate in [
            os.environ.get("SWESMITH_PATH", ""),
            os.path.expanduser("~/SWE-smith"),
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
    """The exact test command for a repo.

    Order of resolution:
      1. A pipeline-level override registered via :func:`resolve_repo_config`
         with ``test_cmd=...`` (catches profile-drift, e.g. axios's mocha→
         vitest→mocha churn where the profile pin says mocha but the PR
         window is vitest-era).
      2. The SWE-smith profile's ``test_cmd``.
    """
    rn = repo_name or (_default_repo_name(repo) if repo else None)
    if rn and rn in _TEST_CMD_OVERRIDES:
        return _TEST_CMD_OVERRIDES[rn]
    profile = find_swesmith_profile(repo=repo, repo_name=repo_name)
    if profile is None:
        raise LookupError(
            f"No SWE-smith profile for {repo or repo_name}. Cannot resolve test_cmd."
        )
    cmd = getattr(profile, "test_cmd", None)
    if not cmd:
        raise LookupError(f"SWE-smith profile for {repo or repo_name} has no test_cmd.")
    return cmd


def register_test_cmd_override(repo_name: str, test_cmd: str) -> None:
    """Pin a test_cmd for a repo, overriding the SWE-smith profile.

    Used by the pipeline's ``--test-cmd`` CLI flag. Must be called before
    any stage that reads ``test_cmd_for_repo``.
    """
    _TEST_CMD_OVERRIDES[repo_name] = test_cmd


def resolve_repo_config(
    repo: str,
    *,
    repo_name: str | None = None,
    repo_url: str | None = None,
    install_cmd: str | None = None,
    swesmith_image: str | None = None,
    test_cmd: str | None = None,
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
        # Prefer the swesmith.source label from the existing cooperbench
        # base image (Stage 0 may have already resolved a fallback like
        # jyangballin/x86_64) before falling back to the profile's default.
        # This propagates Stage 0 --swesmith-image overrides to Stage 1+
        # automatically — see v1.3 typeguard cons #2.
        swesmith_image = (
            _swesmith_image_from_base_label(resolved_name)
            or getattr(profile, "image_name", None)
        )

    if test_cmd:
        register_test_cmd_override(resolved_name, test_cmd)
        resolved_test_cmd = test_cmd
    else:
        profile_cmd = getattr(profile, "test_cmd", None)
        if not profile_cmd:
            raise LookupError(
                f"SWE-smith profile for {repo} has no test_cmd; pass --test-cmd."
            )
        resolved_test_cmd = profile_cmd

    return RepoConfig(
        repo=repo,
        repo_name=resolved_name,
        repo_url=resolved_url,
        runner_type=runner_type,
        install_cmd=install_cmd or "",
        swesmith_image=swesmith_image,
        test_cmd=resolved_test_cmd,
    )


@tenacity.retry(
    retry=tenacity.retry_if_exception_type(litellm.RateLimitError),
    wait=tenacity.wait_exponential(multiplier=2, min=30, max=300),
    stop=tenacity.stop_after_attempt(5),
    before_sleep=tenacity.before_sleep_log(logger, logging.WARNING),
)
def llm_completion(**kwargs):
    return litellm.completion(**kwargs)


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
    "llm_completion",
    "register_test_cmd_override",
]
