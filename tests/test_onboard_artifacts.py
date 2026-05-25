"""Tests for the on-disk Dockerfile + runner bundle written by
:func:`cooperdata.generation.ingest.onboard.convert_pr_to_task`.

These guard the fix for the Go-grading bug: the legacy
``RUNNER_SH_CONDA_TEMPLATE`` baked Python-only conda activation into every
task regardless of language, so Go/Rust/JS images died on
``source /opt/miniconda3/.../conda.sh`` before any test could run.  The
current path uses the language-aware bundle (``UNIVERSAL_RUNNER_SH`` +
``ENV_SETUP_BY_TYPE[lang]`` + per-repo ``test_cmd``); the tests below
exercise that for one Python and three Go repos.
"""
from __future__ import annotations

import os
import stat

import pytest

from cooperdata.eval.languages import ENV_SETUP_BY_TYPE
from cooperdata.eval.runners import UNIVERSAL_RUNNER_SH
from cooperdata.generation.ingest.onboard import (
    DOCKERFILE_TEMPLATE,
    _resolve_swesmith_image,
    _write_runner_bundle,
)
# Aliased to avoid pytest collecting the imported helper as a test by name.
from cooperdata.utils import test_cmd_for_repo as _test_cmd_for_repo

# ---------------------------------------------------------------------------
# Universal runner — regression: must NOT hardcode Python conda activation
# ---------------------------------------------------------------------------


def test_universal_runner_no_hardcoded_conda():
    """The bug we fixed: the legacy template did
    ``source /opt/miniconda3/etc/profile.d/conda.sh`` on line 5, so Go
    images (no miniconda) failed before any test ran.  The universal
    runner must never reintroduce that — language activation belongs in
    ``/etc/cooperdata/env.sh``."""
    assert "/opt/miniconda3" not in UNIVERSAL_RUNNER_SH
    assert "conda activate" not in UNIVERSAL_RUNNER_SH


def test_universal_runner_sources_env_file():
    """The runner's only language hook is sourcing /etc/cooperdata/env.sh."""
    assert "source /etc/cooperdata/env.sh" in UNIVERSAL_RUNNER_SH


def test_universal_runner_reads_baked_test_cmd():
    """The runner ``eval``s whatever lives at /etc/cooperdata/test_cmd.
    That's what makes per-repo customisation possible without per-repo
    runner templates."""
    assert "/etc/cooperdata/test_cmd" in UNIVERSAL_RUNNER_SH


# ---------------------------------------------------------------------------
# Dockerfile template
# ---------------------------------------------------------------------------


def test_dockerfile_template_renders_with_required_inputs():
    df = DOCKERFILE_TEMPLATE.format(
        swesmith_image="swebench/swesmith.x86_64.spf13_1776_cobra.6dec1ae2",
        repo_url="https://github.com/spf13/cobra.git",
        commit_sha="48cea5c87b5299b68c3f5b7f2c67ea948717276f",
    )
    assert df.startswith("FROM swebench/swesmith.x86_64.spf13_1776_cobra")
    assert "git clone https://github.com/spf13/cobra.git repo" in df
    assert "git checkout 48cea5c87b5299b68c3f5b7f2c67ea948717276f" in df


def test_dockerfile_copies_three_runner_artefacts():
    """The Dockerfile must place env.sh, test_cmd, and runner.sh exactly
    where the universal runner expects to find them."""
    df = DOCKERFILE_TEMPLATE.format(
        swesmith_image="img", repo_url="url", commit_sha="sha",
    )
    assert "COPY env.sh /etc/cooperdata/env.sh" in df
    assert "COPY test_cmd /etc/cooperdata/test_cmd" in df
    assert "COPY runner.sh /usr/local/bin/runner.sh" in df
    assert "RUN mkdir -p /patches /etc/cooperdata" in df


def test_dockerfile_entrypoint_is_runner():
    df = DOCKERFILE_TEMPLATE.format(
        swesmith_image="img", repo_url="url", commit_sha="sha",
    )
    assert 'ENTRYPOINT ["/usr/local/bin/runner.sh"]' in df


# ---------------------------------------------------------------------------
# Per-language runner bundle written to disk
# ---------------------------------------------------------------------------


@pytest.fixture
def task_dir(tmp_path):
    d = tmp_path / "task9999"
    d.mkdir()
    return d


def _read_bundle(d):
    return {
        "runner.sh": (d / "runner.sh").read_text(),
        "env.sh": (d / "env.sh").read_text(),
        "test_cmd": (d / "test_cmd").read_text(),
        "runner_mode": stat.S_IMODE((d / "runner.sh").stat().st_mode),
    }


def test_python_bundle_uses_conda_env(task_dir):
    """Python repos still need ``conda activate testbed`` — that's
    correctly the *env.sh*'s job, not the runner's."""
    _write_runner_bundle(task_dir, "flask_task")
    b = _read_bundle(task_dir)

    assert b["runner.sh"] == UNIVERSAL_RUNNER_SH
    assert b["runner_mode"] & 0o111, "runner.sh must be executable"
    assert "conda activate testbed" in b["env.sh"]
    assert b["test_cmd"].endswith("\n")
    assert b["test_cmd"].strip() == _test_cmd_for_repo(repo_name="flask_task").strip()


@pytest.mark.parametrize("repo_name", ["cobra_task", "avro_task", "roaring_task"])
def test_go_bundle_has_no_conda(repo_name, task_dir):
    """Regression: the three Go repos that ran 0% in the qwen35-9b run
    must produce a conda-free env.sh.  This is the literal bug we fixed."""
    _write_runner_bundle(task_dir, repo_name)
    b = _read_bundle(task_dir)

    assert "conda" not in b["env.sh"].lower()
    assert "/opt/miniconda3" not in b["env.sh"]
    assert "/usr/local/go/bin" in b["env.sh"]


@pytest.mark.parametrize("repo_name", ["cobra_task", "avro_task", "roaring_task"])
def test_go_bundle_test_cmd_is_go_test(repo_name, task_dir):
    _write_runner_bundle(task_dir, repo_name)
    assert (task_dir / "test_cmd").read_text().strip() == "go test -v ./..."


def test_universal_runner_is_identical_for_python_and_go(tmp_path):
    """One universal runner.sh — language differences live in env.sh only.
    If this ever fails, someone has reintroduced per-language runner
    templates and we'll be back to maintaining N copies."""
    py = tmp_path / "py"; py.mkdir()
    go = tmp_path / "go"; go.mkdir()
    _write_runner_bundle(py, "flask_task")
    _write_runner_bundle(go, "cobra_task")
    assert (py / "runner.sh").read_text() == (go / "runner.sh").read_text()


# ---------------------------------------------------------------------------
# Swesmith image resolution
# ---------------------------------------------------------------------------


def test_resolve_swesmith_image_returns_override_without_docker():
    """Explicit override short-circuits the docker inspect lookup, so this
    test runs even when docker isn't available."""
    out = _resolve_swesmith_image("cobra_task", "myorg/myimage:tag")
    assert out == "myorg/myimage:tag"


# ---------------------------------------------------------------------------
# Docker-level integration tests — actually run the bundle inside an image
# ---------------------------------------------------------------------------

import shutil  # noqa: E402
import subprocess  # noqa: E402


def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(
        ["docker", "info"], capture_output=True
    ).returncode == 0


def _image_pullable(image: str) -> bool:
    return subprocess.run(
        ["docker", "image", "inspect", image], capture_output=True
    ).returncode == 0


pytestmark_docker = pytest.mark.skipif(
    not _docker_available(),
    reason="docker daemon not reachable — integration tests skipped",
)


@pytestmark_docker
@pytest.mark.parametrize(
    "repo_name,image,path_marker",
    [
        ("cobra_task", "swebench/swesmith.x86_64.spf13_1776_cobra.6dec1ae2",
         "/usr/local/go/bin"),
        ("flask_task", "swebench/swesmith.x86_64.pallets_1776_flask.bc098406",
         "/opt/miniconda3/envs/testbed/bin"),
    ],
    ids=["go-cobra", "python-flask"],
)
def test_bundle_sources_cleanly_in_target_image(
    tmp_path, repo_name, image, path_marker,
):
    """End-to-end: drop the bundle into a SWE-smith image and source env.sh.

    Two assertions:
      1. Sourcing env.sh does NOT print the legacy ``conda.sh: No such
         file`` error (the regression that killed every Go run).
      2. After sourcing, ``$PATH`` contains the language-specific bin dir
         the env was supposed to activate (Go toolchain for Go, conda
         testbed for Python).

    Skipped when docker isn't reachable.  ~30s/image; pulls on demand."""
    if not _image_pullable(image):
        pull = subprocess.run(["docker", "pull", image], capture_output=True)
        if pull.returncode != 0:
            pytest.skip(f"could not pull {image}: {pull.stderr.decode()[:200]}")

    _write_runner_bundle(tmp_path, repo_name)

    cmd = [
        "docker", "run", "--rm",
        "--entrypoint", "bash",
        "-v", f"{tmp_path / 'env.sh'}:/etc/cooperdata/env.sh:ro",
        image,
        "-lc",
        "set +e; "
        "source /etc/cooperdata/env.sh && echo __ENV_OK__ && echo PATH=$PATH",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    out = r.stdout + r.stderr

    assert "conda.sh: No such file or directory" not in out, out
    assert "__ENV_OK__" in out, f"env.sh failed to source:\n{out[-500:]}"
    assert path_marker in out, (
        f"expected {path_marker!r} in PATH after sourcing env.sh:\n{out[-500:]}"
    )
