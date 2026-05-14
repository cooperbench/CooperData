"""Convert SWE-smith Docker images to CooperBench format.

Two-tier conversion:

  Tier 1 (per-repo, done once):
      Pulls a SWE-smith image, clones the real GitHub repo with full git
      history into ``/workspace/repo``, injects a conda-aware runner.sh,
      commits as ``<registry>/cooperdata-<repo>:base``, and optionally
      pushes to Docker Hub.

  Tier 2 (per-task, seconds):
      Starts from the base image, checks out the PR's base commit,
      re-installs the package, and commits as
      ``<registry>/cooperdata-<repo>:task<id>``.

Usage::

    # Tier 1: create + push a base image for Flask
    python -m cooperdata.generation.convert_swesmith base \\
        --swesmith-image jyangballin/swesmith.x86_64.pallets_1776_flask.bc098406 \\
        --github-url https://github.com/pallets/flask.git \\
        --repo-name flask_task --push

    # Tier 2: create a per-task image
    python -m cooperdata.generation.convert_swesmith task \\
        --repo-name flask_task --task-id 5939 --base-commit c34d6e81

    # Batch: convert multiple repos from a JSON config
    python -m cooperdata.generation.convert_swesmith batch \\
        --config repos.json --push
"""

from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()

logger = logging.getLogger(__name__)

CONDA_ACTIVATE = "source /opt/miniconda3/etc/profile.d/conda.sh && conda activate testbed"


# ---------------------------------------------------------------------------
# Docker helpers
# ---------------------------------------------------------------------------

def _docker(*args: str, timeout: int = 600, check: bool = True) -> subprocess.CompletedProcess:
    """Run a docker CLI command."""
    cmd = ["docker", *args]
    logger.debug("$ %s", " ".join(cmd))
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=check)


def _image_exists(image: str) -> bool:
    r = _docker("image", "inspect", image, check=False)
    return r.returncode == 0


def _hub_image_exists(image: str) -> bool:
    """Probe a remote registry for *image* without pulling.

    Returns True iff `docker manifest inspect` succeeds. Used to detect
    profile images that the SWE-smith profile claims exist but were never
    pushed (e.g. arm64 variants on Hub) before issuing a slow pull that
    would 404 silently.
    """
    r = _docker("manifest", "inspect", image, check=False, timeout=60)
    return r.returncode == 0


def _x86_64_fallback(swesmith_image: str) -> str | None:
    """Map a SWE-smith profile image to its published x86_64 equivalent.

    The canonical published image for every profile is at
    ``jyangballin/swesmith.x86_64.<owner>_1776_<repo>.<commit>`` (per the
    convert_swesmith CLI docstring example). When the profile's preferred
    image (e.g. swebench/arm64) doesn't exist on Hub, fall back to this
    one and let Docker emulate via Rosetta on Apple Silicon.

    Returns the fallback image name, or None if *swesmith_image* doesn't
    match the recognised pattern.
    """
    import re
    m = re.match(r"^[^/]+/swesmith\.(?:arm64|x86_64)\.(.+)$", swesmith_image)
    if not m:
        return None
    return f"jyangballin/swesmith.x86_64.{m.group(1)}"


def _exec_in_container(container_id: str, cmd: str, timeout: int = 300) -> subprocess.CompletedProcess:
    """Execute a bash command inside a running container."""
    return _docker(
        "exec", container_id, "bash", "-lc", cmd,
        timeout=timeout, check=False,
    )


# ---------------------------------------------------------------------------
# Tier 1: Per-repo base image
# ---------------------------------------------------------------------------

def convert_repo_base(
    swesmith_image: str,
    github_url: str,
    repo_name: str,
    runner_type: str,
    test_cmd: str,
    *,
    install_cmd: str = "",
    push: bool = False,
    registry: str | None = None,
) -> str:
    """Create a CooperBench base image from a SWE-smith image (Tier 1).

    Steps:
      1. Pull the SWE-smith image.
      2. Start a container.
      3. Clone the real GitHub repo to /workspace/repo (full history).
      4. Re-run ``install_cmd`` from /workspace/repo so any editable
         installs resolve to our working tree (the SWE-smith image's
         existing install points at /testbed, which we don't use).
      5. Bake ``/etc/cooperdata/env.sh``, ``/etc/cooperdata/test_cmd``,
         and the universal ``/usr/local/bin/runner.sh``.
      6. ``docker commit`` as ``<registry>/cooperdata-<repo>:base``.
      7. Optionally push.
    """
    from cooperdata.eval.languages import ENV_SETUP_BY_TYPE
    from cooperdata.eval.runners import install_runner_bundle
    from cooperdata.utils import get_base_image_name

    base_image = get_base_image_name(repo_name, registry=registry)

    # If the profile's image isn't on Hub, fall back to the published
    # jyangballin/x86_64 variant + Rosetta emulation. Avoids a hard
    # Stage 0 failure on Mac/M-series for any repo whose profile claims
    # arm64 but only x86_64 was actually pushed (e.g. agronholm/typeguard
    # in v1.3 typeguard run, 2026-05-10).
    if not _image_exists(swesmith_image) and not _hub_image_exists(swesmith_image):
        fallback = _x86_64_fallback(swesmith_image)
        if fallback and _hub_image_exists(fallback):
            logger.warning(
                "Profile image %s not on Hub; falling back to %s + "
                "DOCKER_DEFAULT_PLATFORM=linux/amd64 (Rosetta-emulated, "
                "≈3-10× slower for CPU-bound steps)",
                swesmith_image, fallback,
            )
            os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
            swesmith_image = fallback
        else:
            raise RuntimeError(
                f"SWE-smith image {swesmith_image} is not on Hub and no "
                f"x86_64 fallback found. Pass --swesmith-image to override."
            )

    logger.info(
        "Converting %s → %s (runner_type=%s, test_cmd=%r)",
        swesmith_image, base_image, runner_type, test_cmd[:80],
    )

    if not _image_exists(swesmith_image):
        logger.info("Pulling %s …", swesmith_image)
        _docker("pull", swesmith_image, timeout=1200)

    r = _docker(
        "run", "-d",
        "--entrypoint", "/bin/bash",
        swesmith_image,
        "-c", "sleep infinity",
    )
    container_id = r.stdout.strip()[:12]
    logger.info("Container started: %s", container_id)

    try:
        logger.info("Cloning %s into /workspace/repo …", github_url)
        result = _exec_in_container(
            container_id,
            f"mkdir -p /workspace && git clone {github_url} /workspace/repo",
            timeout=600,
        )
        if result.returncode != 0:
            raise RuntimeError(f"git clone failed: {result.stderr}")

        # Re-run install_cmd from our working tree so editable installs
        # (and any other setup) point at /workspace/repo rather than the
        # SWE-smith image's default /testbed checkout.
        if install_cmd.strip():
            logger.info("Re-running install_cmd in /workspace/repo …")
            # Source the language env so conda activate / PATH are set up.
            env_sh = ENV_SETUP_BY_TYPE.get(runner_type, "")
            cmd = (
                f"set -e; cd /workspace/repo; {env_sh}\n{install_cmd}"
            )
            r = _exec_in_container(container_id, cmd, timeout=600)
            if r.returncode != 0:
                logger.warning(
                    "install_cmd returned %d; tail:\n%s",
                    r.returncode, (r.stdout + r.stderr)[-800:],
                )

        # JS/TS: install a modern Node toolchain. The SWE-smith images ship
        # Node 18, but post-2024 JS tooling (vitest's rolldown bundler,
        # node:util.styleText, etc.) needs Node 20+. Install Node 22 LTS via
        # NodeSource so the per-task __prepare_runtime hook has a Node binary
        # capable of running the repo's tests. Idempotent: if Node 22 is
        # already present, this is a no-op.
        if runner_type == "js":
            logger.info("Installing Node 22 LTS via NodeSource …")
            # SWE-smith JS images often ship Node 18 at /usr/local/bin (ahead
            # of /usr/bin in PATH). NodeSource installs Node 22 to /usr/bin,
            # so without overriding the symlink the old binary still wins.
            node_install = (
                "set -e; "
                "if ! /usr/bin/node -v 2>/dev/null | grep -q '^v22\\.'; then "
                "  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null 2>&1; "
                "  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends nodejs >/dev/null 2>&1; "
                "fi; "
                "for b in node npm npx; do "
                "  if [ -e /usr/bin/$b ]; then ln -sf /usr/bin/$b /usr/local/bin/$b; fi; "
                "done; "
                "node -v; npm -v"
            )
            r = _exec_in_container(container_id, node_install, timeout=300)
            if r.returncode != 0:
                logger.warning(
                    "Node 22 install returned %d; tail:\n%s",
                    r.returncode, (r.stdout + r.stderr)[-800:],
                )
            else:
                logger.info("Node toolchain ready: %s", r.stdout.strip().replace("\n", " / "))

        # Bake the env + test_cmd + runner.sh.
        logger.info("Baking runner bundle (env.sh + test_cmd + runner.sh) …")
        install_runner_bundle(container_id, runner_type, test_cmd)

        _exec_in_container(container_id, "mkdir -p /patches")

        # Remove SWE-smith's /testbed checkout. Our pipeline and eval agents
        # both operate on /workspace/repo, and a stale duplicate checkout at
        # /testbed confuses agents into working in the wrong directory
        # (they `cd /testbed`, see tests pass against swesmith's pre-baked
        # state, and submit empty patches). Package installs were already
        # redone in /workspace/repo above, so nothing depends on /testbed.
        logger.info("Removing leftover /testbed checkout …")
        _exec_in_container(container_id, "rm -rf /testbed")

        logger.info("Committing as %s …", base_image)
        _docker(
            "commit",
            "--change", 'ENTRYPOINT ["/usr/local/bin/runner.sh"]',
            "--change", "WORKDIR /workspace/repo",
            "--change", f'LABEL swesmith.source="{swesmith_image}"',
            "--change", f'LABEL cooperdata.repo_url="{github_url}"',
            "--change", f'LABEL cooperdata.runner_type="{runner_type}"',
            container_id, base_image,
        )

    finally:
        _docker("rm", "-f", container_id, check=False)

    if push:
        logger.info("Pushing %s …", base_image)
        _docker("push", base_image, timeout=1200)
        logger.info("Pushed %s", base_image)

    logger.info("Base image ready: %s", base_image)
    return base_image


# ---------------------------------------------------------------------------
# Tier 2: Per-task image
# ---------------------------------------------------------------------------

def convert_task(
    repo_name: str,
    task_id: int,
    base_commit: str,
    *,
    registry: str | None = None,
    install_cmd: str = "pip install -e .",
) -> str:
    """Create a per-task image from the base image (Tier 2).

    Checks out the correct commit and re-installs the package.
    Takes ~5-10 seconds.

    Returns the task image name.
    """
    from cooperdata.utils import get_base_image_name, get_image_name

    base_image = get_base_image_name(repo_name, registry=registry)
    task_image = get_image_name(repo_name, task_id)

    if _image_exists(task_image):
        logger.info("Task image already exists: %s", task_image)
        return task_image

    if not _image_exists(base_image):
        raise RuntimeError(
            f"Base image not found: {base_image}\n"
            f"Run 'python -m cooperdata.generation.convert_swesmith base' first."
        )

    logger.info("Creating task image %s (commit %s) …", task_image, base_commit[:10])
    t0 = time.time()

    r = _docker(
        "run", "-d",
        "--entrypoint", "/bin/bash",
        base_image,
        "-c", "sleep infinity",
    )
    container_id = r.stdout.strip()[:12]

    try:
        # Checkout the specific commit
        result = _exec_in_container(
            container_id,
            f"cd /workspace/repo && git checkout {base_commit}",
        )
        if result.returncode != 0:
            raise RuntimeError(f"git checkout failed: {result.stderr}")

        # Re-install package (skip for non-Python if install_cmd is empty/none)
        if install_cmd and install_cmd.strip():
            if install_cmd.startswith("pip") or "pip" in install_cmd:
                run_cmd = f"{CONDA_ACTIVATE} && cd /workspace/repo && {install_cmd}"
            else:
                run_cmd = f"cd /workspace/repo && {install_cmd}"
            result = _exec_in_container(container_id, run_cmd, timeout=120)
            if result.returncode != 0:
                logger.warning("install_cmd returned %d: %s", result.returncode, result.stderr[-500:])

        # Commit with correct entrypoint
        _docker(
            "commit",
            "--change", 'ENTRYPOINT ["/usr/local/bin/runner.sh"]',
            "--change", "WORKDIR /workspace/repo",
            container_id, task_image,
        )

    finally:
        _docker("rm", "-f", container_id, check=False)

    elapsed = time.time() - t0
    logger.info("Task image ready: %s (%.1fs)", task_image, elapsed)
    return task_image


# ---------------------------------------------------------------------------
# Batch helpers
# ---------------------------------------------------------------------------

def convert_batch_repos(
    repo_configs: list[dict],
    *,
    push: bool = False,
    concurrency: int = 2,
    registry: str | None = None,
) -> list[dict]:
    """Convert multiple repos in parallel (Tier 1 batch).

    Each entry in *repo_configs* needs ``repo`` (``owner/repo``).  Everything
    else (swesmith_image, repo_name, runner_type, test_cmd, github_url) is
    resolved from the SWE-smith profile.

    Returns a list of result dicts.
    """
    from cooperdata.utils import resolve_repo_config, test_cmd_for_repo

    results = []

    def _do_one(cfg: dict) -> dict:
        repo = cfg["repo"]
        try:
            rc = resolve_repo_config(
                repo,
                repo_name=cfg.get("repo_name"),
                repo_url=cfg.get("github_url"),
                swesmith_image=cfg.get("swesmith_image"),
            )
            if not rc.swesmith_image:
                raise RuntimeError(f"no SWE-smith image for {repo}")
            test_cmd = cfg.get("test_cmd") or test_cmd_for_repo(repo=repo)
            img = convert_repo_base(
                swesmith_image=rc.swesmith_image,
                github_url=rc.repo_url,
                repo_name=rc.repo_name,
                runner_type=rc.runner_type,
                test_cmd=test_cmd,
                install_cmd=rc.install_cmd,
                push=push,
                registry=registry,
            )
            return {"repo": repo, "status": "ok", "image": img}
        except Exception as e:
            logger.error("Failed to convert %s: %s", repo, e)
            return {"repo": repo, "status": "failed", "error": str(e)}

    if concurrency <= 1:
        for cfg in repo_configs:
            results.append(_do_one(cfg))
    else:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {pool.submit(_do_one, cfg): cfg for cfg in repo_configs}
            for f in as_completed(futures):
                results.append(f.result())

    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="convert_swesmith",
        description="Convert SWE-smith Docker images to CooperBench format.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # --- base ---
    base_p = sub.add_parser(
        "base",
        help="Tier 1: create a per-repo base image. All inputs except --repo "
             "are auto-resolved from the SWE-smith profile; explicit flags override.",
    )
    base_p.add_argument("--repo", required=True,
                        help="GitHub owner/repo, e.g. spf13/cobra")
    base_p.add_argument("--swesmith-image",
                        help="Override the auto-resolved source image.")
    base_p.add_argument("--github-url",
                        help="Override the auto-resolved clone URL.")
    base_p.add_argument("--repo-name",
                        help="Override the auto-resolved dataset name.")
    base_p.add_argument("--runner-type",
                        choices=["python", "go", "js", "rust"],
                        help="Override the auto-resolved runner kind.")
    base_p.add_argument("--push", action="store_true")
    base_p.add_argument("--registry")
    base_p.add_argument("--test-cmd", default=None,
                        help="Override the test_cmd auto-resolved from the "
                             "SWE-smith profile. Use when the profile pin "
                             "predates a test-runner migration (e.g. axios "
                             "profile says 'npm run test:mocha' but vitest-"
                             "era PR bases need 'npm run test:vitest').")
    base_p.add_argument("--install-cmd", default=None,
                        help="Override install_cmd.")

    # --- task ---
    task_p = sub.add_parser("task", help="Tier 2: create a per-task image from base")
    task_p.add_argument("--repo-name", required=True)
    task_p.add_argument("--task-id", type=int, required=True)
    task_p.add_argument("--base-commit", required=True)
    task_p.add_argument("--registry")
    task_p.add_argument("--install-cmd", default="pip install -e .")

    # --- batch ---
    batch_p = sub.add_parser("batch", help="Tier 1 batch: convert multiple repos")
    batch_p.add_argument("--config", required=True, help="JSON file with list of repo configs")
    batch_p.add_argument("--push", action="store_true")
    batch_p.add_argument("--concurrency", type=int, default=2)
    batch_p.add_argument("--registry")

    # Add --verbose to each subparser so it works positionally
    for p in (base_p, task_p, batch_p):
        p.add_argument("-v", "--verbose", action="store_true")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    for name in ("urllib3", "docker", "httpcore", "httpx"):
        logging.getLogger(name).setLevel(logging.WARNING)

    if args.command == "base":
        from cooperdata.utils import resolve_repo_config
        rc = resolve_repo_config(
            args.repo,
            repo_name=args.repo_name,
            repo_url=args.github_url,
            swesmith_image=args.swesmith_image,
            install_cmd=args.install_cmd,
            test_cmd=args.test_cmd,
        )
        if not rc.swesmith_image:
            raise SystemExit(
                f"Could not resolve a SWE-smith image for {args.repo}. "
                f"Pass --swesmith-image explicitly."
            )
        convert_repo_base(
            swesmith_image=rc.swesmith_image,
            github_url=rc.repo_url,
            repo_name=rc.repo_name,
            runner_type=args.runner_type or rc.runner_type,
            test_cmd=rc.test_cmd,
            install_cmd=rc.install_cmd,
            push=args.push,
            registry=args.registry,
        )
    elif args.command == "task":
        convert_task(
            repo_name=args.repo_name,
            task_id=args.task_id,
            base_commit=args.base_commit,
            registry=args.registry,
            install_cmd=args.install_cmd,
        )
    elif args.command == "batch":
        with open(args.config) as f:
            configs = json.load(f)
        results = convert_batch_repos(
            configs, push=args.push,
            concurrency=args.concurrency, registry=args.registry,
        )
        ok = sum(1 for r in results if r["status"] == "ok")
        print(f"\nBatch complete: {ok}/{len(results)} repos converted")
        for r in results:
            status = "OK" if r["status"] == "ok" else f"FAILED: {r.get('error', '')[:80]}"
            print(f"  {r['repo']}: {status}")


if __name__ == "__main__":
    main()
