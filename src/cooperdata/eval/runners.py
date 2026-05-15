"""The universal ``runner.sh`` + helpers to install it.

There is **one** runner.sh for every language.  Per-repo variance comes
from two files baked into the Docker image at build time:

  * ``/etc/cooperdata/env.sh`` — language env setup (PATH exports for
    Go/JS/Rust, ``conda activate testbed`` for Python).  Written at
    ``convert_swesmith base`` time from the language module's ``ENV_SETUP``.
  * ``/etc/cooperdata/test_cmd`` — the exact test command for this repo.
    Written from ``profile.test_cmd`` (which SWE-smith has tuned per repo —
    pydantic uses ``uv run pytest …``, axios uses ``npm run test:mocha``,
    tokio uses ``cargo test --features full``, etc.).

The runner does NOT hand-roll test invocation; it simply ``eval``s the
baked command.  Scoping to files from the agent's tests.patch is done by
appending the file list to that command.
"""
from __future__ import annotations

import base64
import textwrap

from cooperdata.eval.container import exec_in_container
from cooperdata.eval.languages import ENV_SETUP_BY_TYPE


# The one-and-only runner.sh template.
UNIVERSAL_RUNNER_SH = textwrap.dedent("""\
    #!/bin/bash
    # CooperData runner.sh — applies patches then runs the repo-specific test
    # command baked at /etc/cooperdata/test_cmd.  Language-specific env setup
    # (PATH exports, conda activation) lives in /etc/cooperdata/env.sh.
    set -e

    # Load language env (sets PATH / activates conda / etc).  mini-swe-agent
    # invokes us via ``bash -lc`` which resets PATH through /etc/profile, so
    # this is required even when the base image has PATH via ENV.
    if [ -f /etc/cooperdata/env.sh ]; then
        # shellcheck source=/dev/null
        source /etc/cooperdata/env.sh
    fi

    cleanup() {
        cd /workspace/repo 2>/dev/null || true
        git reset --hard HEAD 2>/dev/null || true
        git clean -fdx 2>/dev/null || true
    }
    trap cleanup EXIT INT TERM

    TEST_PATCH="$1"
    FEATURE_PATCH="$2"

    if [[ -z "$TEST_PATCH" ]]; then
        echo "Usage: runner.sh <test_patch> [feature_patch]"
        exit 1
    fi

    cd /workspace/repo
    git reset --hard HEAD
    git clean -fdx

    if [[ -n "$FEATURE_PATCH" ]]; then
        echo "Applying feature patch: $FEATURE_PATCH"
        if [[ -f "/patches/$FEATURE_PATCH" ]]; then
            git apply --ignore-whitespace --ignore-space-change "/patches/$FEATURE_PATCH" \\
                || git apply --3way "/patches/$FEATURE_PATCH"
        else
            echo "Error: Feature patch not found at /patches/$FEATURE_PATCH"
            exit 1
        fi
    fi

    echo "Applying test patch: $TEST_PATCH"
    if [[ -f "/patches/$TEST_PATCH" ]]; then
        git apply --ignore-whitespace --ignore-space-change "/patches/$TEST_PATCH" \\
            || git apply --3way "/patches/$TEST_PATCH"
    else
        echo "Error: Test patch not found at /patches/$TEST_PATCH"
        exit 1
    fi

    if [ ! -f /etc/cooperdata/test_cmd ]; then
        echo "Error: /etc/cooperdata/test_cmd missing — image was not built by 'convert_swesmith base'."
        exit 1
    fi
    TEST_CMD=$(cat /etc/cooperdata/test_cmd)

    # Language-specific runtime prep, defined by env.sh (e.g. JS: `npm install`
    # to restore node_modules wiped by `git clean -fdx` above). Runs AFTER
    # patches so package.json edits in the patch are honoured; runs BEFORE
    # __scoped_test_cmd so any newly-installed test files exist on disk.
    if declare -F __prepare_runtime >/dev/null 2>&1; then
        __prepare_runtime
    fi

    # If env.sh defined a language-specific __scoped_test_cmd, use it to
    # scope the test run to only the tests added by this patch.  This is
    # critical because many swesmith-tracked repos have pre-existing flaky
    # tests in their main branch — running the full suite would fail on
    # noise unrelated to the agent's feature.
    if declare -F __scoped_test_cmd >/dev/null 2>&1; then
        TEST_CMD=$(__scoped_test_cmd "$TEST_CMD" "$TEST_PATCH")
    fi

    echo "+ $TEST_CMD"
    # Clear positional args so commands inside TEST_CMD (notably Python's
    # `source .../activate`) don't receive the runner's $1/$2.
    set --
    eval "$TEST_CMD"

    echo "Test execution completed!"
""")


def env_setup_for(runner_type: str) -> str:
    """Return the shell snippet that will be baked at ``/etc/cooperdata/env.sh``."""
    if runner_type not in ENV_SETUP_BY_TYPE:
        raise ValueError(f"Unknown runner type: {runner_type!r}")
    return ENV_SETUP_BY_TYPE[runner_type]


# Sourced by /etc/profile in every login shell.  mini-swe-agent runs the
# generation/refine/combine agent's commands via ``bash -lc``, and
# /etc/profile resets PATH — so a language toolchain that lives off the
# default PATH (cargo in /usr/local/cargo/bin, go in /usr/local/go/bin, …)
# is invisible to the agent even though the base image sets it via ENV.
# runner.sh already sources env.sh for the test run; this does the same for
# the agent's *own* interactive commands (cargo build, go test, …) so it can
# actually iterate instead of burning its step budget on "command not found".
PROFILE_D_SCRIPT = textwrap.dedent("""\
    # CooperData: expose the language toolchain in login shells.
    if [ -f /etc/cooperdata/env.sh ]; then
        . /etc/cooperdata/env.sh
    fi
""")


def install_runner_bundle(
    container_id: str,
    runner_type: str,
    test_cmd: str,
) -> None:
    """Write env.sh + test_cmd + runner.sh into a live container.

    Used both at base-image build (convert_swesmith.convert_repo_base) and
    at verify time (eval.verify) to refresh outdated artefacts without
    rebuilding the whole image.
    """
    env_sh = env_setup_for(runner_type)
    for path, content in (
        ("/etc/cooperdata/env.sh", env_sh),
        ("/etc/cooperdata/test_cmd", test_cmd.rstrip() + "\n"),
        ("/usr/local/bin/runner.sh", UNIVERSAL_RUNNER_SH),
        ("/etc/profile.d/cooperdata.sh", PROFILE_D_SCRIPT),
    ):
        encoded = base64.b64encode(content.encode()).decode()
        r = exec_in_container(
            container_id,
            f"mkdir -p $(dirname {path}) && echo '{encoded}' | base64 -d > {path}",
            timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError(f"install_runner_bundle: failed to write {path}: {r.stderr[:200]}")
    exec_in_container(container_id, "chmod +x /usr/local/bin/runner.sh", timeout=15)


__all__ = [
    "UNIVERSAL_RUNNER_SH",
    "env_setup_for",
    "install_runner_bundle",
]
