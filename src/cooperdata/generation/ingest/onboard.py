"""PR-to-Dataset adapter -- converts SWE-smith instance JSONL into
CooperBench task directories (Dockerfile, runner.sh, feature.md, patches),
builds Docker images, and validates that patches apply and tests pass.

The default invocation runs the **full pipeline** (convert → build →
validate).  Individual stages can be skipped with ``--skip-build`` /
``--skip-validate``.

Usage::

    # Full pipeline: convert + build + validate
    python -m cooperdata.generation.onboard \\
        --input logs/pr_collection/tasks/pallets-flask-insts.jsonl \\
        --repo-name flask_task \\
        --repo-url https://github.com/pallets/flask.git

    # Convert only (no Docker)
    python -m cooperdata.generation.onboard \\
        --input logs/pr_collection/tasks/pallets-flask-insts.jsonl \\
        --repo-name flask_task \\
        --repo-url https://github.com/pallets/flask.git \\
        --skip-build --skip-validate

    # Live collection + full pipeline
    python -m cooperdata.generation.onboard \\
        --collect pallets/flask \\
        --repo-name flask_task \\
        --repo-url https://github.com/pallets/flask.git
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import subprocess
import textwrap
import time
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from cooperdata.utils import DEFAULT_DATASET_DIR

load_dotenv()

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Per-task result tracking
# ---------------------------------------------------------------------------

@dataclass
class TaskResult:
    """Status of each pipeline stage for one PR / task."""
    pull_number: int
    task_dir: Path | None = None

    convert_ok: bool | None = None
    convert_error: str | None = None

    build_ok: bool | None = None
    build_error: str | None = None

    validate_ok: bool | None = None
    validate_output: str | None = None
    validate_error: str | None = None

    skipped_build: bool = False
    skipped_validate: bool = False
    duration_seconds: float = 0.0

    @property
    def overall_ok(self) -> bool:
        """True only when every non-skipped stage succeeded."""
        if self.convert_ok is False:
            return False
        if not self.skipped_build and self.build_ok is False:
            return False
        if not self.skipped_validate and self.validate_ok is False:
            return False
        return True

    def to_dict(self) -> dict:
        return {
            "pull_number": self.pull_number,
            "task_dir": str(self.task_dir) if self.task_dir else None,
            "convert_ok": self.convert_ok,
            "convert_error": self.convert_error,
            "build_ok": self.build_ok,
            "build_error": self.build_error,
            "validate_ok": self.validate_ok,
            "validate_output": self.validate_output,
            "validate_error": self.validate_error,
            "skipped_build": self.skipped_build,
            "skipped_validate": self.skipped_validate,
            "duration_seconds": self.duration_seconds,
            "overall_ok": self.overall_ok,
        }


# ---------------------------------------------------------------------------
# Filtering (thin wrapper — collect.py has the main logic)
# ---------------------------------------------------------------------------

def filter_candidates(
    jsonl_path: str | Path,
    min_test_lines: int = 5,
    max_patch_files: int = 10,
) -> list[dict]:
    """Load JSONL and keep only PRs that have a usable test_patch."""
    from cooperdata.generation.ingest.collect import filter_instances

    return filter_instances(
        Path(jsonl_path),
        min_test_lines=min_test_lines,
        max_patch_files=max_patch_files,
    )


# ---------------------------------------------------------------------------
# Dockerfile template
# ---------------------------------------------------------------------------
#
# The on-disk Dockerfile + runner artefacts let anyone reproduce a task's
# image via plain ``docker build dataset/<repo>/task<id>/`` without needing
# cooperdata installed.  Three files are COPYed in:
#
#   * ``runner.sh`` — :data:`cooperdata.eval.runners.UNIVERSAL_RUNNER_SH`
#     (sources ``/etc/cooperdata/env.sh``, then evals ``/etc/cooperdata/test_cmd``).
#   * ``env.sh``    — language-specific env setup (PATH for Go/JS/Rust,
#     conda activation for Python) from :data:`ENV_SETUP_BY_TYPE`.
#   * ``test_cmd``  — the repo's SWE-smith ``profile.test_cmd``.

DOCKERFILE_TEMPLATE = textwrap.dedent("""\
    FROM {swesmith_image}

    # Clone the real repo with full git history at the PR's base commit.
    WORKDIR /workspace
    RUN git clone {repo_url} repo && \\
        cd repo && \\
        git checkout {commit_sha}

    RUN mkdir -p /patches /etc/cooperdata

    COPY env.sh /etc/cooperdata/env.sh
    COPY test_cmd /etc/cooperdata/test_cmd
    COPY runner.sh /usr/local/bin/runner.sh
    RUN chmod +x /usr/local/bin/runner.sh

    WORKDIR /workspace/repo
    ENTRYPOINT ["/usr/local/bin/runner.sh"]
""")


def _resolve_swesmith_image(repo_name: str, override: str | None) -> str:
    """Best-effort resolve of the SWE-smith source image for *repo_name*.

    Order: explicit override → label on the local cooperbench base image
    (set by ``convert_swesmith base``) → the base image name itself."""
    if override:
        return override
    from cooperdata.utils import get_base_image_name
    base = get_base_image_name(repo_name)
    r = subprocess.run(
        ["docker", "inspect", "--format",
         "{{index .Config.Labels \"swesmith.source\"}}", base],
        capture_output=True, text=True,
    )
    return r.stdout.strip() or base


def _write_runner_bundle(task_dir: Path, repo_name: str) -> None:
    """Write ``runner.sh`` + ``env.sh`` + ``test_cmd`` next to the Dockerfile.

    Uses the same canonical sources as ``install_runner_bundle`` so the
    on-disk artefacts and the image-baked artefacts can never diverge."""
    from cooperdata.eval.languages import ENV_SETUP_BY_TYPE
    from cooperdata.eval.runners import UNIVERSAL_RUNNER_SH
    from cooperdata.utils import runner_type_for_repo, test_cmd_for_repo

    runner_type = runner_type_for_repo(repo_name=repo_name)
    (task_dir / "runner.sh").write_text(UNIVERSAL_RUNNER_SH)
    os.chmod(task_dir / "runner.sh", 0o755)
    (task_dir / "env.sh").write_text(ENV_SETUP_BY_TYPE[runner_type])
    (task_dir / "test_cmd").write_text(
        test_cmd_for_repo(repo_name=repo_name).rstrip() + "\n"
    )


# ---------------------------------------------------------------------------
# feature.md generation via LLM
# ---------------------------------------------------------------------------

FEATURE_MD_SYSTEM_PROMPT = (
    "You are writing a feature spec for a coding agent.  The agent will "
    "read this spec and implement the feature.  They have the codebase "
    "but not the original patch and not the tests (tests are hidden; "
    "the agent's implementation is graded against them).\n\n"
    "Format:\n"
    "- **Title**: one line.\n"
    "- Body: free-form prose describing what the agent needs to build. "
    "Use code blocks for example calls or short repros when they make "
    "the contract clearer.  No fixed sub-headings.\n"
    "- **Files to modify**: comma-separated source paths as a hint to "
    "where the agent should start.  Skip changelog files (CHANGES.rst, "
    "CHANGELOG.md, etc.), documentation paths (docs/, README.*), and "
    "any other non-code files.\n\n"
    "Describe observable behaviour, not implementation.  Name new public "
    "API (functions, parameters, config keys, exceptions); do not name "
    "private fields, internal helpers, or specific algorithms -- those "
    "are the agent's choice.  Describe what's NEW or CHANGED; unchanged "
    "behaviour is inferable from the codebase.  Be tight.\n\n"
    "Every public name, signature, config key, error type/code, and exact "
    "message or output string that the reference tests assert on MUST be "
    "stated in the spec -- the implementer cannot guess them.\n\n"
    "Output ONLY the finished spec, starting with the **Title** line.  "
    "No reasoning, no notes to yourself, no commentary about the "
    "reference implementation.\n\n"
    "Use \"should\" / \"currently\" / \"previously\" voice.  Avoid PR-merged "
    "phrases (\"now does X\", \"the updated behavior\", \"this change adds Y\") "
    "-- the change has not happened yet from the reader's perspective.\n"
)

FEW_SHOT_EXAMPLES = [
    {
        "role": "user",
        "content": (
            "Reference change: the `groupby()` filter in Jinja2 needs a "
            "`case_sensitive` keyword so grouping can be case-insensitive, "
            "matching sort() behaviour.\n\n"
            "Source files touched: src/jinja2/filters.py"
        ),
    },
    {
        "role": "assistant",
        "content": textwrap.dedent("""\
            **Title**: groupby() filter is case-sensitive but sort() defaults to case-insensitive

            When `groupby()` and `sort()` are applied to the same dataset, they produce different orderings: `sort()` is case-insensitive by default but `groupby()` is always case-sensitive.  Templates that use both filters on the same field break in surprising ways.

            `groupby()` (and its async variant `groupby_async()`) should accept a `case_sensitive` keyword, defaulting to `False`, matching `sort()`.  When `False`, mixed-case keys group together using the case of the first occurrence; when `True`, the legacy case-sensitive behaviour is preserved.  Within a resulting group the items keep their original casing -- the case-fold only affects the grouping key.

            ```jinja
            {# items = [{"x": "A"}, {"x": "a"}, {"x": "B"}] #}
            {% for k, g in items|groupby("x") %}{{ k }}: {{ g }}{% endfor %}
            {# default (case_sensitive=False) -> "A: [{x:A}, {x:a}]  B: [{x:B}]" #}

            {% for k, g in items|groupby("x", case_sensitive=true) %}...{% endfor %}
            {# case_sensitive=True -> separate "A" and "a" groups (legacy) #}
            ```

            **Files to modify**: src/jinja2/filters.py"""),
    },
    {
        "role": "user",
        "content": (
            "Reference change: `click.edit()` needs to accept an iterable of "
            "filenames so multiple files can be opened in the editor at once.\n\n"
            "Source files touched: src/click/_termui_impl.py, src/click/termui.py"
        ),
    },
    {
        "role": "assistant",
        "content": textwrap.dedent("""\
            **Title**: click.edit() should accept multiple filenames

            `click.edit()` only takes a single filename today.  Opening several files in one editor session (e.g. multiple buffers in vim, multiple tabs in vscode) requires either calling `edit()` repeatedly or reaching into private Click APIs.

            `click.edit()` should accept either a single filename string OR an iterable of filename strings for its `filename` parameter.  When an iterable is given, every filename is passed as a separate argument to the editor command.  Behaviour with a single string is unchanged.

            ```python
            click.edit(filename="a.txt")               # unchanged: one file
            click.edit(filename=["a.txt", "b.txt"])    # new: multiple buffers
            ```

            **Files to modify**: src/click/_termui_impl.py, src/click/termui.py"""),
    },
]


def generate_feature_md(
    problem_statement: str | None,
    patch: str,
    test_patch: str | None = None,
    model_name: str = "gemini/gemini-3-flash-preview",
    *,
    attempts: int = 3,
    backoff_seconds: float = 5.0,
) -> str:
    """Use an LLM to produce a feature.md from PR data.

    Retries up to *attempts* times with exponential backoff on LLM errors
    or unusable output (see :func:`feature_md_problem`).  Raises
    :class:`FeatureMdGenerationError` if every attempt fails.
    """
    import litellm
    from cooperdata.utils import llm_completion

    parts: list[str] = []
    parts.append(
        "Below is reference material for the feature you must describe.  "
        "Do NOT describe it as already shipped or merged -- the implementing "
        "agent has not made these changes yet; you are writing the spec they "
        "will read to implement it.  Write in issue voice (\"currently...\", "
        "\"should...\", \"previously...\")."
    )

    if problem_statement and problem_statement.strip():
        parts.append(
            f"Original issue context (the user-visible problem):\n"
            f"{problem_statement.strip()}"
        )

    patch_files = re.findall(r"^\+\+\+ b/(.+)$", patch, re.MULTILINE)
    parts.append(f"Source files touched by the reference change: {', '.join(patch_files)}")

    patch_lines = patch.splitlines()
    if len(patch_lines) > 200:
        snippet = "\n".join(patch_lines[:150]) + "\n\n... (truncated) ...\n\n" + "\n".join(patch_lines[-30:])
    else:
        snippet = patch
    parts.append(
        f"Reference implementation (for your context, NOT for verbatim "
        f"description -- the implementing agent will write their own version):\n"
        f"```diff\n{snippet}\n```"
    )

    if test_patch and test_patch.strip():
        test_snippet = test_patch if len(test_patch.splitlines()) <= 80 else "\n".join(test_patch.splitlines()[:60])
        parts.append(
            f"Reference tests (for context only -- tests are HIDDEN from the "
            f"implementing agent, but feature.md must cover behaviours these "
            f"tests check):\n```diff\n{test_snippet}\n```"
        )

    user_msg = "\n\n".join(parts)

    messages = [
        {"role": "system", "content": FEATURE_MD_SYSTEM_PROMPT},
        *FEW_SHOT_EXAMPLES,
        {"role": "user", "content": user_msg},
    ]

    # max_tokens=4000: the v1.1 feature.md format has more sections
    # (Behavioural contract, New public surface, Branches and edge cases)
    # so the typical response is longer than the original 1500-token cap.
    #
    # v1.5: retry with backoff and validate the output.  Pre-v1.5 callers
    # wrote the exception text (litellm.Timeout) or a truncated reasoning
    # transcript straight into feature.md — check B found 4 such features
    # in arrow_task.  On final failure we RAISE; callers must fail the
    # feature rather than save a placeholder.
    last_problem = "no attempt made"
    for attempt in range(1, attempts + 1):
        try:
            response = llm_completion(
                model=model_name,
                messages=messages,
                temperature=0.3,
                max_tokens=4000,
            )
            choice = response.choices[0]
            text = (choice.message.content or "").strip()
            problem = feature_md_problem(text)
            if problem is None and getattr(choice, "finish_reason", None) == "length":
                problem = "response truncated (finish_reason=length)"
            if problem is None:
                return text
            last_problem = problem
        except Exception as e:
            last_problem = f"{type(e).__name__}: {e}"
        logger.warning(
            "feature.md generation attempt %d/%d rejected: %s",
            attempt, attempts, last_problem[:200],
        )
        if attempt < attempts:
            time.sleep(backoff_seconds * (2 ** (attempt - 1)))
    raise FeatureMdGenerationError(
        f"feature.md generation failed after {attempts} attempts: {last_problem}"
    )


class FeatureMdGenerationError(RuntimeError):
    """Raised when no usable feature.md could be produced."""


# Minimum body length for a usable spec.  The shortest legitimate
# feature.md in the dataset at v1.5 is ~580 chars; placeholders were ~116.
FEATURE_MD_MIN_CHARS = 200

# Markers of a leaked chain-of-thought transcript instead of a spec
# (arrow task1107/feature3: "*Wait*, the reference implementation for
# `dehumanize` uses ...").
_REASONING_MARKERS = re.compile(
    r"(^\s*[*\-]*\s*\*?wait\*?,)"
    r"|(\bthe reference implementation (uses|adds|does|has|returns)\b)"
    r"|(\b(let me|i need to|i should|i will now|okay, so)\b)",
    re.IGNORECASE | re.MULTILINE,
)


def feature_md_problem(text: str) -> str | None:
    """Return why *text* is not a usable feature.md, or None if it is.

    Deterministic checks only: non-empty, long enough, has a ``**Title**``
    line near the top, is not a placeholder, and does not read like a
    reasoning transcript that quotes the reference implementation.
    """
    if not text or not text.strip():
        return "empty response"
    stripped = text.strip()
    if "description generation failed" in stripped or "description failed" in stripped:
        return "placeholder text"
    if len(stripped) < FEATURE_MD_MIN_CHARS:
        return f"too short ({len(stripped)} chars < {FEATURE_MD_MIN_CHARS})"
    head = "\n".join(stripped.splitlines()[:5])
    if "**Title**" not in head:
        return "missing **Title** line at top"
    hits = _REASONING_MARKERS.findall(stripped)
    if len(hits) >= 2:
        return f"looks like a reasoning transcript ({len(hits)} reasoning markers)"
    return None


# ---------------------------------------------------------------------------
# Docker image building
# ---------------------------------------------------------------------------

def _image_exists(image_name: str) -> bool:
    """Return True if a Docker image is available locally."""
    result = subprocess.run(
        ["docker", "image", "inspect", image_name],
        capture_output=True,
    )
    return result.returncode == 0


def build_task_image(
    repo_name: str,
    task_id: int,
    dataset_dir: Path | None = None,
) -> tuple[bool, str]:
    """Build and tag a Docker image for a task directory.

    Returns ``(success, error_message)``.
    """
    from cooperdata.utils import get_image_name

    dataset_dir = dataset_dir or Path(DEFAULT_DATASET_DIR)
    task_dir = dataset_dir / repo_name / f"task{task_id}"
    image_name = get_image_name(repo_name, task_id)

    if not task_dir.exists():
        msg = f"Task directory not found: {task_dir}"
        logger.error(msg)
        return False, msg

    logger.info("Building image %s from %s …", image_name, task_dir)
    result = subprocess.run(
        ["docker", "build", "-t", image_name, str(task_dir)],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        msg = result.stderr[-2000:] if result.stderr else "unknown build error"
        logger.error("Docker build failed for task%d:\n%s", task_id, msg)
        return False, msg

    logger.info("Image built: %s", image_name)
    return True, ""


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_task(
    repo_name: str,
    task_id: int,
    dataset_dir: Path | None = None,
    auto_build: bool = False,
) -> dict:
    """Apply patches inside the built image and verify tests pass.

    If *auto_build* is True and the image doesn't exist locally, it will be
    built first.

    Returns a dict with keys: ``passed``, ``output``, ``error``.
    """
    from cooperdata.utils import get_image_name

    dataset_dir = dataset_dir or Path(DEFAULT_DATASET_DIR)
    task_dir = dataset_dir / repo_name / f"task{task_id}"
    feature_dir = task_dir / "feature1"
    image_name = get_image_name(repo_name, task_id)

    if not feature_dir.exists():
        return {"passed": False, "output": "", "error": f"feature1 dir not found: {feature_dir}"}

    if not _image_exists(image_name):
        if auto_build:
            logger.info("Image %s not found — building automatically …", image_name)
            ok, err = build_task_image(repo_name, task_id, dataset_dir=dataset_dir)
            if not ok:
                return {"passed": False, "output": "", "error": f"auto-build failed: {err}"}
        else:
            return {"passed": False, "output": "", "error": f"Image not found: {image_name}"}

    patches_dir = feature_dir.resolve()

    logger.info("Validating %s/task%d (image %s) …", repo_name, task_id, image_name)
    try:
        result = subprocess.run(
            [
                "docker", "run", "--rm",
                "-v", f"{patches_dir}:/patches",
                image_name,
                "tests.patch", "feature.patch",
            ],
            capture_output=True,
            text=True,
            timeout=600,
        )
    except subprocess.TimeoutExpired:
        return {"passed": False, "output": "", "error": "docker run timed out (600s)"}

    passed = result.returncode == 0
    output = result.stdout + result.stderr
    if passed:
        logger.info("Validation PASSED for task%d", task_id)
    else:
        logger.warning("Validation FAILED for task%d (exit %d)", task_id, result.returncode)

    return {"passed": passed, "output": output, "error": None}


# ---------------------------------------------------------------------------
# Single-task conversion
# ---------------------------------------------------------------------------

def convert_pr_to_task(
    instance: dict,
    repo_name: str,
    repo_url: str,
    dataset_dir: Path | None = None,
    install_cmd: str = "",
    model_name: str = "gemini/gemini-3-flash-preview",
    swesmith_image: str | None = None,
) -> Path:
    """Create a task directory from one SWE-smith instance and build its image.

    Writes::

        dataset_unverified/{repo_name}/task{pull_number}/
            Dockerfile          # FROM <swesmith>; COPY env.sh test_cmd runner.sh
            runner.sh           # universal runner — same template for every language
            env.sh              # language-specific PATH/conda setup
            test_cmd            # repo-specific SWE-smith profile.test_cmd
            feature1/
                feature.md
                feature.patch
                tests.patch

    and calls :func:`convert_swesmith.convert_task` to materialise the
    per-task Docker image from the repo's SWE-smith base.  The on-disk
    artefacts let anyone reproduce the image via ``docker build`` without
    cooperdata installed; they are derived from the same canonical sources
    (:data:`UNIVERSAL_RUNNER_SH`, :data:`ENV_SETUP_BY_TYPE`,
    :func:`test_cmd_for_repo`) so they cannot drift from the image bake.
    """
    dataset_dir = dataset_dir or Path(DEFAULT_DATASET_DIR)
    task_id = instance["pull_number"]
    task_dir = dataset_dir / repo_name / f"task{task_id}"
    feature_dir = task_dir / "feature1"
    feature_dir.mkdir(parents=True, exist_ok=True)

    (feature_dir / "feature.patch").write_text(instance["patch"])
    (feature_dir / "tests.patch").write_text(instance["test_patch"])
    logger.info("Wrote patches for PR #%d", task_id)

    _write_runner_bundle(task_dir, repo_name)

    dockerfile = DOCKERFILE_TEMPLATE.format(
        swesmith_image=_resolve_swesmith_image(repo_name, swesmith_image),
        repo_url=repo_url,
        commit_sha=instance["base_commit"],
    )
    (task_dir / "Dockerfile").write_text(dockerfile)

    from cooperdata.generation.ingest.convert_swesmith import convert_task
    convert_task(
        repo_name=repo_name,
        task_id=task_id,
        base_commit=instance["base_commit"],
        install_cmd=install_cmd,
    )

    logger.info("Generating feature.md for PR #%d via %s …", task_id, model_name)
    try:
        feature_md = generate_feature_md(
            problem_statement=instance.get("problem_statement"),
            patch=instance["patch"],
            test_patch=instance.get("test_patch"),
            model_name=model_name,
        )
    except FeatureMdGenerationError:
        # v1.5: don't leave a half-built task (patches but no spec) behind.
        import shutil
        shutil.rmtree(task_dir, ignore_errors=True)
        raise
    (feature_dir / "feature.md").write_text(feature_md)
    logger.info("Wrote feature.md for PR #%d", task_id)

    return task_dir


# ---------------------------------------------------------------------------
# Pipeline orchestrator
# ---------------------------------------------------------------------------

def run_pipeline(
    candidates: list[dict],
    repo_name: str,
    repo_url: str,
    dataset_dir: Path | None = None,
    install_cmd: str = 'pip install -e ".[test]" || pip install -e . && pip install pytest',
    reinstall_cmd: str = 'pip install -e ".[test]" || pip install -e .\npip install pytest pytest-xdist pytest_mock',
    system_deps: str = "git curl build-essential",
    base_image: str = "python:3.11-slim",
    model_name: str = "gemini/gemini-3-flash-preview",
    skip_build: bool = False,
    skip_validate: bool = False,
    use_swesmith: bool = False,
) -> list[TaskResult]:
    """Run the full onboarding pipeline: convert → build → validate.

    When *use_swesmith* is True, the Docker image is created via the
    SWE-smith converter (Tier 2) during the convert stage, so the
    separate build stage is skipped automatically.

    Each candidate is processed independently; a failure in one PR does not
    stop processing of subsequent PRs.

    Returns a list of :class:`TaskResult` objects (one per candidate).
    """
    dataset_dir = dataset_dir or Path(DEFAULT_DATASET_DIR)

    if use_swesmith:
        skip_build = True

    results: list[TaskResult] = []

    for i, inst in enumerate(candidates, 1):
        pr = inst["pull_number"]
        logger.info(
            "=== [%d/%d] PR #%d ===",
            i, len(candidates), pr,
        )
        t0 = time.time()
        tr = TaskResult(pull_number=pr, skipped_build=skip_build, skipped_validate=skip_validate)

        # --- Stage 1: Convert -----------------------------------------------
        try:
            task_dir = convert_pr_to_task(
                instance=inst,
                repo_name=repo_name,
                repo_url=repo_url,
                dataset_dir=dataset_dir,
                install_cmd=install_cmd,
                model_name=model_name,
            )
            tr.convert_ok = True
            tr.task_dir = task_dir
        except Exception as exc:
            logger.exception("Convert failed for PR #%d", pr)
            tr.convert_ok = False
            tr.convert_error = str(exc)
            tr.duration_seconds = time.time() - t0
            results.append(tr)
            continue  # skip build+validate for this PR

        # --- Stage 2: Build Docker image ------------------------------------
        if not skip_build:
            ok, err = build_task_image(repo_name, pr, dataset_dir=dataset_dir)
            tr.build_ok = ok
            if not ok:
                tr.build_error = err
                tr.duration_seconds = time.time() - t0
                results.append(tr)
                continue  # skip validate if build failed
        else:
            logger.info("Skipping Docker build for task%d (--skip-build)", pr)

        # --- Stage 3: Validate patches + tests ------------------------------
        if not skip_validate:
            vr = validate_task(
                repo_name, pr,
                dataset_dir=dataset_dir,
                auto_build=skip_build,  # if we skipped explicit build, let validate auto-build
            )
            tr.validate_ok = vr["passed"]
            tr.validate_output = vr.get("output", "")
            if vr.get("error"):
                tr.validate_error = vr["error"]
        else:
            logger.info("Skipping validation for task%d (--skip-validate)", pr)

        tr.duration_seconds = time.time() - t0
        results.append(tr)

    return results


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def print_report(results: list[TaskResult]) -> None:
    """Print a human-readable summary table to stdout."""
    passed = sum(1 for r in results if r.overall_ok)
    total = len(results)

    print(f"\n{'=' * 72}")
    print(f"  Pipeline Report: {passed}/{total} tasks fully succeeded")
    print(f"{'=' * 72}")
    print(f"  {'PR':>7s}  {'Convert':>8s}  {'Build':>8s}  {'Validate':>9s}  {'Time':>6s}  Status")
    print(f"  {'---':>7s}  {'-------':>8s}  {'-----':>8s}  {'--------':>9s}  {'----':>6s}  ------")

    for r in results:
        def _status(ok: bool | None, skipped: bool) -> str:
            if skipped:
                return "skip"
            if ok is None:
                return "-"
            return "ok" if ok else "FAIL"

        cvt = _status(r.convert_ok, False)
        bld = _status(r.build_ok, r.skipped_build)
        val = _status(r.validate_ok, r.skipped_validate)
        secs = f"{r.duration_seconds:.0f}s"
        overall = "PASS" if r.overall_ok else "FAIL"

        print(f"  #{r.pull_number:>6d}  {cvt:>8s}  {bld:>8s}  {val:>9s}  {secs:>6s}  {overall}")

        if r.convert_error:
            print(f"           convert error: {r.convert_error[:120]}")
        if r.build_error:
            print(f"           build error: {r.build_error[:120]}")
        if r.validate_error:
            print(f"           validate error: {r.validate_error[:120]}")

    print(f"{'=' * 72}\n")


def save_report(results: list[TaskResult], path: Path) -> None:
    """Write the full pipeline report as JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "total": len(results),
        "passed": sum(1 for r in results if r.overall_ok),
        "tasks": [r.to_dict() for r in results],
    }
    path.write_text(json.dumps(data, indent=2, default=str))
    logger.info("Report saved to %s", path)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Onboard GitHub PRs into CooperBench dataset format",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            By default the full pipeline runs: filter → convert → build → validate.
            Use --skip-build and/or --skip-validate to omit stages.

            Examples:

              # Full pipeline from existing JSONL
              python -m cooperdata.generation.onboard \\
                  --input logs/pr_collection/tasks/pallets-flask-insts.jsonl \\
                  --repo-name flask_task \\
                  --repo-url https://github.com/pallets/flask.git

              # Collect live + full pipeline
              python -m cooperdata.generation.onboard \\
                  --collect pallets/flask \\
                  --repo-name flask_task \\
                  --repo-url https://github.com/pallets/flask.git

              # Convert only (no Docker)
              python -m cooperdata.generation.onboard \\
                  --input logs/pr_collection/tasks/pallets-flask-insts.jsonl \\
                  --repo-name flask_task \\
                  --repo-url https://github.com/pallets/flask.git \\
                  --skip-build --skip-validate
        """),
    )

    # Input source
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "--input",
        dest="input_path",
        help="Path to instances JSONL (from collect.py or SWE-smith)",
    )
    input_group.add_argument(
        "--collect",
        dest="collect_repo",
        help="Collect PRs live from this GitHub repo (e.g. pallets/flask)",
    )

    # Repo identity
    parser.add_argument("--repo-name", required=True, help="CooperBench repo name (e.g. flask_task)")
    parser.add_argument("--repo-url", required=True, help="Git clone URL for the repository")

    # Template parameters
    parser.add_argument(
        "--install-cmd",
        default='pip install -e ".[test]" || pip install -e . && pip install pytest',
        help="pip install command for Dockerfile",
    )
    parser.add_argument(
        "--reinstall-cmd",
        default='pip install -e ".[test]" || pip install -e .\npip install pytest pytest-xdist pytest_mock',
        help="pip reinstall command for runner.sh (after patch application)",
    )
    parser.add_argument("--base-image", default="python:3.11-slim")
    parser.add_argument("--system-deps", default="git curl build-essential")
    parser.add_argument("--model", default="gemini/gemini-3-flash-preview", help="LLM model for feature.md generation")
    parser.add_argument("--dataset-dir", type=Path, default=Path(DEFAULT_DATASET_DIR))
    parser.add_argument("--max-pulls", type=int, default=50, help="Max PRs to collect (with --collect)")

    # Stage control
    parser.add_argument("--skip-build", action="store_true", help="Skip Docker image building")
    parser.add_argument("--skip-validate", action="store_true", help="Skip patch validation in containers")

    # Filtering
    parser.add_argument("--min-test-lines", type=int, default=5)
    parser.add_argument("--max-patch-files", type=int, default=10)

    # Output
    parser.add_argument(
        "--report",
        type=Path,
        help="Path to save JSON report (default: logs/onboard/{repo_name}_report.json)",
    )

    args = parser.parse_args()

    # --- Resolve candidates --------------------------------------------------
    if args.collect_repo:
        from cooperdata.generation.ingest.collect import collect_and_filter

        candidates = collect_and_filter(
            args.collect_repo,
            "logs/pr_collection",
            max_pulls=args.max_pulls,
            min_test_lines=args.min_test_lines,
            max_patch_files=args.max_patch_files,
        )
    else:
        candidates = filter_candidates(
            args.input_path,
            min_test_lines=args.min_test_lines,
            max_patch_files=args.max_patch_files,
        )

    if not candidates:
        logger.error("No candidates found after filtering.")
        return

    logger.info("Pipeline starting: %d candidates, stages: convert%s%s",
                len(candidates),
                "" if args.skip_build else " → build",
                "" if args.skip_validate else " → validate")

    # --- Run pipeline --------------------------------------------------------
    results = run_pipeline(
        candidates=candidates,
        repo_name=args.repo_name,
        repo_url=args.repo_url,
        dataset_dir=args.dataset_dir,
        install_cmd=args.install_cmd,
        reinstall_cmd=args.reinstall_cmd,
        system_deps=args.system_deps,
        base_image=args.base_image,
        model_name=args.model,
        skip_build=args.skip_build,
        skip_validate=args.skip_validate,
    )

    # --- Report --------------------------------------------------------------
    print_report(results)

    report_path = args.report or Path(f"logs/onboard/{args.repo_name}_report.json")
    save_report(results, report_path)

    passed = sum(1 for r in results if r.overall_ok)
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
