"""PR collection wrapper -- fetches GitHub PRs via SWE-smith and filters
them for use as CooperBench seed features.

Usage::

    # Collect PRs from a repo, build instances, and filter
    python -m cooperdata.generation.collect \\
        --repo pallets/flask --output logs/pr_collection --max-pulls 50

    # Filter an existing instances JSONL only
    python -m cooperdata.generation.collect \\
        --filter logs/pr_collection/tasks/pallets-flask-insts.jsonl \\
        --min-test-lines 5
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Stage 1: Fetch raw PRs
# ---------------------------------------------------------------------------

def collect_prs(
    repo: str,
    output_dir: Path,
    max_pulls: int = 200,
    token: str | None = None,
) -> Path:
    """Fetch merged PRs from a GitHub repo and write them to JSONL.

    Uses the GitHub REST API directly (no swesmith dependency).
    Returns the path to the raw PRs JSONL file.
    """
    import urllib.request

    token = token or os.environ.get("GITHUB_TOKEN", "")
    prs_dir = Path(output_dir) / "prs"
    prs_dir.mkdir(parents=True, exist_ok=True)

    repo_slug = repo.replace("/", "-")
    prs_path = prs_dir / f"{repo_slug}-prs.jsonl"

    if prs_path.exists():
        logger.info("Raw PRs file already exists: %s — skipping collection", prs_path)
        return prs_path

    logger.info("Collecting PRs from %s (max %d)…", repo, max_pulls)
    headers = {"User-Agent": "cooperdata", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    import urllib.error

    pulls: list[dict] = []
    page = 1
    while len(pulls) < max_pulls:
        per_page = min(100, max_pulls - len(pulls))
        url = (
            f"https://api.github.com/repos/{repo}/pulls"
            f"?state=closed&sort=updated&direction=desc&per_page={per_page}&page={page}"
        )
        page_pulls = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req) as r:
                    page_pulls = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 403):
                    reset_ts = int(e.headers.get("X-RateLimit-Reset", time.time() + 60))
                    wait = max(10, reset_ts - time.time()) + 5
                    logger.warning("Rate limit (HTTP %d) — sleeping %.0fs", e.code, wait)
                    time.sleep(wait)
                elif e.code in (500, 502, 503, 504):
                    wait = 10 * (attempt + 1)
                    logger.warning("Transient error (HTTP %d) — retrying in %ds", e.code, wait)
                    time.sleep(wait)
                else:
                    raise
        if page_pulls is None:
            logger.warning("Failed to fetch page %d after retries, stopping", page)
            break
        if not page_pulls:
            break
        merged = [p for p in page_pulls if p.get("merged_at")]
        pulls.extend(merged)
        logger.info("Page %d: %d merged PRs (total so far: %d)", page, len(merged), len(pulls))
        if len(page_pulls) < per_page:
            break
        page += 1
        time.sleep(1)

    with open(prs_path, "w") as f:
        for pr in pulls[:max_pulls]:
            print(json.dumps(pr), file=f)

    logger.info("Saved %d raw PRs to %s", len(pulls), prs_path)
    return prs_path


# ---------------------------------------------------------------------------
# Stage 2: Build structured instances from raw PRs
# ---------------------------------------------------------------------------

def _gh_request(url: str, headers: dict) -> tuple[bytes, dict]:
    """Make a GitHub API request, respecting rate limits. Returns (body, response_headers)."""
    import urllib.error
    import urllib.request

    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req) as r:
                body = r.read()
                resp_headers = dict(r.headers)

            # Proactively sleep if we're running low on quota
            remaining = int(resp_headers.get("X-RateLimit-Remaining", 999))
            reset_ts = int(resp_headers.get("X-RateLimit-Reset", 0))
            if remaining < 100:
                wait = max(0, reset_ts - time.time()) + 5
                logger.warning("GitHub rate limit low (%d remaining) — sleeping %.0fs", remaining, wait)
                time.sleep(wait)

            return body, resp_headers

        except urllib.error.HTTPError as e:
            if e.code in (429, 403):
                reset_ts = int(e.headers.get("X-RateLimit-Reset", time.time() + 60))
                wait = max(10, reset_ts - time.time()) + 5
                logger.warning("GitHub rate limit hit (HTTP %d) — sleeping %.0fs", e.code, wait)
                time.sleep(wait)
            elif e.code in (500, 502, 503, 504):
                wait = 10 * (attempt + 1)
                logger.warning("GitHub transient error (HTTP %d) — retrying in %ds", e.code, wait)
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"GitHub API failed after retries: {url}")


def _gh_get(url: str, headers: dict) -> dict | list:
    body, _ = _gh_request(url, headers)
    return json.loads(body)


def _split_diff(full_diff: str) -> tuple[str, str]:
    """Split a unified diff into feature patch and test patch by filename."""
    test_patterns = ("test_", "_test.py", "_test.go", "_test.ts", "_test.js",
                     ".spec.ts", ".spec.js", ".test.ts", ".test.js",
                     "/tests/", "/test/", "__tests__/")
    feature_lines: list[str] = []
    test_lines: list[str] = []
    current: list[str] = []
    is_test = False

    for line in full_diff.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current:
                (test_lines if is_test else feature_lines).extend(current)
                current = []
            filename = line.split(" b/", 1)[-1].strip()
            is_test = any(p in filename for p in test_patterns)
        current.append(line)

    if current:
        (test_lines if is_test else feature_lines).extend(current)

    return "".join(feature_lines), "".join(test_lines)


def build_instances(
    prs_path: Path,
    output_path: Path,
    token: str | None = None,
    sleep_interval: int = 2,
    max_instances: int = 0,
    pr_offset: int = 0,
    pr_limit: int = 0,
) -> Path:
    """Convert raw PR JSONL into SWE-bench-style instances using GitHub API.

    Uses the compare API (merge_commit_sha^ → merge_commit_sha) to get a diff
    that is guaranteed to apply cleanly at base_commit.

    ``pr_offset`` / ``pr_limit`` window into the raw PRs list (after the
    pre-filter for merged status) so the caller can build instances one batch
    at a time without re-fetching already-processed PRs.

    Returns the path to the instances JSONL file.
    """
    token = token or os.environ.get("GITHUB_TOKEN", "")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    headers = {
        "User-Agent": "cooperdata",
        "Accept": "application/vnd.github.diff",  # raw diff format
    }
    if token:
        headers["Authorization"] = f"token {token}"

    json_headers = dict(headers)
    json_headers["Accept"] = "application/vnd.github+json"

    # Resume support
    seen: set[str] = set()
    if output_path.exists():
        with open(output_path) as f:
            for line in f:
                try:
                    seen.add(json.loads(line)["instance_id"])
                except (json.JSONDecodeError, KeyError):
                    pass
        logger.info("Resuming — %d instances already processed", len(seen))

    prs_path = Path(prs_path)
    with open(prs_path) as pf:
        pulls = [json.loads(line) for line in pf]

    first_pr = pulls[0]
    repo_full = first_pr.get("base", {}).get("repo", {}).get("full_name", "")
    if not repo_full:
        repo_full = "/".join(prs_path.stem.replace("-prs", "").split("-", 1))
    owner, name = repo_full.split("/", 1) if "/" in repo_full else (repo_full, "")

    # Apply windowing: only process the slice [pr_offset : pr_offset + pr_limit]
    if pr_offset or pr_limit:
        end = (pr_offset + pr_limit) if pr_limit else len(pulls)
        pulls = pulls[pr_offset:end]
        logger.info("PR window: offset=%d limit=%d → %d PRs to process",
                    pr_offset, pr_limit, len(pulls))

    write_mode = "a" if seen else "w"
    written = 0

    with open(output_path, write_mode) as out:
        for ix, pull in enumerate(pulls):
            if pull.get("merged_at") is None:
                continue

            pr_num = pull["number"]
            instance_id = f"{owner}__{name}-{pr_num}"
            if instance_id in seen:
                continue

            # Pre-filter using PR metadata before making any extra API calls
            # Note: list API may omit these fields; only filter when present and non-zero
            additions = pull.get("additions") or 0
            deletions = pull.get("deletions") or 0
            changed_files = pull.get("changed_files") or 0
            total_lines = additions + deletions
            if total_lines and (total_lines < 5 or total_lines > 1000):
                continue
            if changed_files and changed_files > 15:
                continue

            merge_sha = pull.get("merge_commit_sha", "")
            if not merge_sha:
                time.sleep(sleep_interval)
                continue

            try:
                # Get the merge commit to find its parent (the true base)
                commit_data = _gh_get(
                    f"https://api.github.com/repos/{owner}/{name}/commits/{merge_sha}",
                    json_headers,
                )
                parents = commit_data.get("parents", [])
                if not parents:
                    time.sleep(sleep_interval)
                    continue
                base_commit = parents[0]["sha"]

                # Use raw diff format: guaranteed to apply at base_commit
                diff_body, _ = _gh_request(
                    f"https://api.github.com/repos/{owner}/{name}/compare/{base_commit}...{merge_sha}",
                    headers,  # Accept: application/vnd.github.diff
                )
                full_diff = diff_body.decode("utf-8", errors="replace")

                patch, test_patch = _split_diff(full_diff)
            except Exception as exc:
                logger.warning("Skipping PR #%s: %s", pr_num, exc)
                time.sleep(sleep_interval)
                continue

            if not patch:
                time.sleep(sleep_interval)
                continue

            body = pull.get("body") or ""
            title = pull.get("title") or ""
            problem_statement = f"{title}\n\n{body}".strip()

            instance = {
                "repo": f"{owner}/{name}",
                "pull_number": pr_num,
                "instance_id": instance_id,
                "base_commit": base_commit,  # merge_commit_sha^ — applies cleanly
                "patch": patch,
                "test_patch": test_patch,
                "problem_statement": problem_statement,
                "created_at": pull.get("created_at", ""),
            }
            print(json.dumps(instance), file=out, flush=True)
            written += 1

            if max_instances and written >= max_instances:
                logger.info("Reached max_instances=%d, stopping early", max_instances)
                break

            if ix % 20 == 0:
                logger.info("Progress: %d/%d PRs, %d instances written", ix + 1, len(pulls), written)

            time.sleep(sleep_interval)

    logger.info("Done — %d instances written to %s", written, output_path)
    return output_path


# ---------------------------------------------------------------------------
# Stage 3: Filter instances for CooperBench quality
# ---------------------------------------------------------------------------

_NON_TEST_CODE_EXTENSIONS = {
    ".yaml", ".yml", ".json", ".toml", ".cfg", ".ini", ".md",
    ".rst", ".txt", ".lock", ".xml", ".html", ".css",
}


def _has_runnable_test_files(test_patch: str) -> bool:
    """Return True if the test_patch touches at least one runnable test source
    file (e.g. ``.py``), as opposed to only CI configs or docs."""
    import re as _re

    for m in _re.finditer(r"^\+\+\+ b/(.+)$", test_patch, _re.MULTILINE):
        path = m.group(1)
        if not path or path.startswith("/dev/null"):
            continue
        ext = os.path.splitext(path)[1].lower()
        if ext in _NON_TEST_CODE_EXTENSIONS:
            continue
        if path.startswith(".github/"):
            continue
        return True
    return False


def filter_instances(
    instances_path: Path,
    min_test_lines: int = 5,
    max_patch_lines: int = 500,
    max_patch_files: int = 10,
    require_description: bool = False,
) -> list[dict]:
    """Read an instances JSONL and return only those suitable as seed features.

    Filters applied:
    - Must have a non-empty ``test_patch``
    - ``test_patch`` must contain at least one runnable test source file
    - ``test_patch`` must have >= *min_test_lines* lines
    - ``patch`` must have <= *max_patch_lines* lines
    - ``patch`` must touch <= *max_patch_files* files
    - Optionally must have a non-empty ``problem_statement``
    """
    instances_path = Path(instances_path)
    candidates: list[dict] = []

    with open(instances_path) as f:
        for line in f:
            inst = json.loads(line)
            test_patch = inst.get("test_patch", "").strip()
            patch = inst.get("patch", "").strip()

            if not test_patch:
                continue
            if not _has_runnable_test_files(test_patch):
                continue
            if len(test_patch.splitlines()) < min_test_lines:
                continue
            if len(patch.splitlines()) > max_patch_lines:
                continue

            # Count distinct files in patch (diff --git a/... b/...)
            file_count = sum(
                1 for l in patch.splitlines() if l.startswith("diff --git")
            )
            if file_count > max_patch_files:
                continue

            if require_description and not inst.get("problem_statement", "").strip():
                continue

            candidates.append(inst)

    logger.info(
        "Filtered %s → %d candidates (min_test=%d, max_patch=%d, max_files=%d%s)",
        instances_path.name,
        len(candidates),
        min_test_lines,
        max_patch_lines,
        max_patch_files,
        ", require_desc" if require_description else "",
    )
    return candidates


# ---------------------------------------------------------------------------
# Convenience: run the full pipeline
# ---------------------------------------------------------------------------

def collect_and_filter(
    repo: str,
    output_dir: str | Path,
    max_pulls: int = 200,
    sleep_interval: int = 2,
    **filter_kwargs,
) -> list[dict]:
    """Collect PRs, build instances, and filter — all in one call."""
    output_dir = Path(output_dir)
    repo_slug = repo.replace("/", "-")

    prs_path = collect_prs(repo, output_dir, max_pulls=max_pulls)
    insts_path = output_dir / "tasks" / f"{repo_slug}-insts.jsonl"
    build_instances(prs_path, insts_path, sleep_interval=sleep_interval)
    return filter_instances(insts_path, **filter_kwargs)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Collect GitHub PRs and filter for CooperBench seed features",
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--repo",
        help="GitHub owner/name to collect PRs from (e.g. pallets/flask)",
    )
    group.add_argument(
        "--filter",
        dest="filter_path",
        help="Path to an existing instances JSONL to filter only",
    )

    parser.add_argument("--output", default="logs/pr_collection", help="Output directory (default: logs/pr_collection)")
    parser.add_argument("--max-pulls", type=int, default=200, help="Max PRs to fetch (default: 200)")
    parser.add_argument("--sleep", type=int, default=2, help="Seconds between GitHub API calls (default: 2)")
    parser.add_argument("--min-test-lines", type=int, default=5, help="Min lines in test_patch (default: 5)")
    parser.add_argument("--max-patch-lines", type=int, default=500, help="Max lines in patch (default: 500)")
    parser.add_argument("--max-patch-files", type=int, default=10, help="Max files touched by patch (default: 10)")
    parser.add_argument("--require-description", action="store_true", help="Only keep PRs with a problem_statement")

    args = parser.parse_args()

    filter_kwargs = dict(
        min_test_lines=args.min_test_lines,
        max_patch_lines=args.max_patch_lines,
        max_patch_files=args.max_patch_files,
        require_description=args.require_description,
    )

    if args.filter_path:
        candidates = filter_instances(Path(args.filter_path), **filter_kwargs)
    else:
        candidates = collect_and_filter(
            args.repo,
            args.output,
            max_pulls=args.max_pulls,
            sleep_interval=args.sleep,
            **filter_kwargs,
        )

    print(f"\n{'=' * 60}")
    print(f"Candidates: {len(candidates)}")
    for c in candidates:
        has_desc = bool(c.get("problem_statement", "").strip())
        test_lines = len(c.get("test_patch", "").splitlines())
        patch_lines = len(c.get("patch", "").splitlines())
        print(
            f"  PR #{c['pull_number']:5d}  "
            f"patch={patch_lines:3d}L  test={test_lines:3d}L  "
            f"desc={'yes' if has_desc else 'no ':3s}"
        )
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
