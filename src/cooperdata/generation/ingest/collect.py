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
import re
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


# Matches a path that is a test file. Anchored on path segments so a
# top-level `test/index.js` matches (the old substring `/test/` required a
# leading slash and silently misclassified top-level test dirs as feature
# code — see Qix-/color, every PR had an empty test_patch). Covers both the
# directory convention (test/ tests/ __tests__/ spec/ at any depth) and the
# suffix convention (_test.* / .spec.* / .test.*).
_TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec)/"          # test dir at any depth incl. top level
    r"|(^|/)test_[^/]*$"                      # test_ prefixed file
    r"|_test\.(py|go|ts|js|tsx|jsx|rs)$"      # _test.* suffix
    r"|\.(spec|test)\.(ts|js|tsx|jsx)$"       # .spec/.test suffix
)


def _split_diff(full_diff: str) -> tuple[str, str]:
    """Split a unified diff into feature patch and test patch by filename."""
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
            is_test = bool(_TEST_PATH_RE.search(filename))
        current.append(line)

    if current:
        (test_lines if is_test else feature_lines).extend(current)

    return "".join(feature_lines), "".join(test_lines)


def _build_one_instance(
    pull: dict, owner: str, name: str, headers: dict, json_headers: dict
) -> dict | None:
    """Fetch + assemble one instance dict. Returns None on skip/error.

    Pure function: no shared state, safe to call from a worker thread.
    """
    if pull.get("merged_at") is None:
        return None

    pr_num = pull["number"]
    instance_id = f"{owner}__{name}-{pr_num}"

    additions = pull.get("additions") or 0
    deletions = pull.get("deletions") or 0
    changed_files = pull.get("changed_files") or 0
    total_lines = additions + deletions
    if total_lines and (total_lines < 5 or total_lines > 1000):
        return None
    if changed_files and changed_files > 15:
        return None

    merge_sha = pull.get("merge_commit_sha", "")
    if not merge_sha:
        return None

    try:
        commit_data = _gh_get(
            f"https://api.github.com/repos/{owner}/{name}/commits/{merge_sha}",
            json_headers,
        )
        parents = commit_data.get("parents", [])
        if not parents:
            return None
        base_commit = parents[0]["sha"]

        diff_body, _ = _gh_request(
            f"https://api.github.com/repos/{owner}/{name}/compare/{base_commit}...{merge_sha}",
            headers,
        )
        full_diff = diff_body.decode("utf-8", errors="replace")
        patch, test_patch = _split_diff(full_diff)
    except Exception as exc:
        logger.warning("Skipping PR #%s: %s", pr_num, exc)
        return None

    if not patch:
        return None

    body = pull.get("body") or ""
    title = pull.get("title") or ""
    problem_statement = f"{title}\n\n{body}".strip()

    return {
        "repo": f"{owner}/{name}",
        "pull_number": pr_num,
        "instance_id": instance_id,
        "base_commit": base_commit,
        "patch": patch,
        "test_patch": test_patch,
        "problem_statement": problem_statement,
        "created_at": pull.get("created_at", ""),
    }


def build_instances(
    prs_path: Path,
    output_path: Path,
    token: str | None = None,
    sleep_interval: int = 0,
    max_instances: int = 0,
    max_workers: int = 24,
    target_candidates: int = 0,
    candidate_filter_kwargs: dict | None = None,
    progress_every: int = 50,
) -> Path:
    """Convert raw PR JSONL into SWE-bench-style instances using GitHub API.

    Uses the compare API (merge_commit_sha^ → merge_commit_sha) to get a diff
    that is guaranteed to apply cleanly at base_commit.

    Parallelism: PRs are fetched concurrently in ``max_workers`` threads;
    GitHub's authenticated quota (5000 req/hr) is the limiting factor and
    ``_gh_request`` already pauses when the remaining-quota header is low.
    The legacy ``sleep_interval`` param defaults to 0 — concurrent fetches
    don't need a per-call sleep.

    Early-stop modes:
      - ``max_instances`` caps total instances written
      - ``target_candidates`` caps when ``filter_instances(written) >= N``
        (interleaved candidate accumulation — saves API budget when most
        of the corpus you'd fetch is going to be filtered out anyway).

    Returns the path to the instances JSONL file.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from threading import Lock

    token = token or os.environ.get("GITHUB_TOKEN", "")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    headers = {
        "User-Agent": "cooperdata",
        "Accept": "application/vnd.github.diff",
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

    if not pulls:
        logger.warning("No PRs in %s", prs_path)
        return output_path

    first_pr = pulls[0]
    repo_full = first_pr.get("base", {}).get("repo", {}).get("full_name", "")
    if not repo_full:
        repo_full = "/".join(prs_path.stem.replace("-prs", "").split("-", 1))
    owner, name = repo_full.split("/", 1) if "/" in repo_full else (repo_full, "")

    # Skip already-seen PRs upfront
    pulls = [
        p for p in pulls
        if f"{owner}__{name}-{p.get('number','')}" not in seen
        and p.get("merged_at") is not None
    ]
    logger.info("Building %d instances from %s with %d workers (target_candidates=%s, max_instances=%s)",
                len(pulls), repo_full, max_workers,
                target_candidates or "—", max_instances or "—")

    write_mode = "a" if seen else "w"
    written = 0
    candidates_so_far = 0
    file_lock = Lock()
    stop_event = __import__("threading").Event()

    # Optional in-stream filter for target_candidates mode
    if candidate_filter_kwargs is None:
        candidate_filter_kwargs = {}

    def _is_candidate(inst: dict) -> bool:
        test_patch = inst.get("test_patch", "").strip()
        patch = inst.get("patch", "").strip()
        if not test_patch or not patch:
            return False
        if not _has_runnable_test_files(test_patch):
            return False
        min_test_lines = candidate_filter_kwargs.get("min_test_lines", 5)
        max_patch_lines = candidate_filter_kwargs.get("max_patch_lines", 500)
        max_patch_files = candidate_filter_kwargs.get("max_patch_files", 10)
        if len(test_patch.splitlines()) < min_test_lines:
            return False
        if len(patch.splitlines()) > max_patch_lines:
            return False
        file_count = sum(1 for l in patch.splitlines() if l.startswith("diff --git"))
        if file_count > max_patch_files:
            return False
        return True

    out_f = open(output_path, write_mode)
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(_build_one_instance, p, owner, name, headers, json_headers): p
                for p in pulls
            }
            try:
                for fut in as_completed(futures):
                    if stop_event.is_set():
                        break
                    inst = fut.result()
                    if inst is None:
                        continue
                    with file_lock:
                        out_f.write(json.dumps(inst) + "\n")
                        out_f.flush()
                        written += 1
                        if _is_candidate(inst):
                            candidates_so_far += 1

                    if written % progress_every == 0:
                        logger.info(
                            "Progress: %d/%d PRs fetched, %d instances, %d candidates",
                            written, len(pulls), written, candidates_so_far,
                        )

                    if max_instances and written >= max_instances:
                        logger.info("Reached max_instances=%d, stopping early",
                                    max_instances)
                        stop_event.set()
                    if target_candidates and candidates_so_far >= target_candidates:
                        logger.info(
                            "Reached target_candidates=%d (after %d instances), "
                            "stopping early", target_candidates, written,
                        )
                        stop_event.set()
            finally:
                if stop_event.is_set():
                    # Cancel pending work to release threads quickly
                    for f in futures:
                        f.cancel()
    finally:
        out_f.close()

    logger.info("Done — %d instances written to %s (%d candidates)",
                written, output_path, candidates_so_far)

    # Diagnostic: if target_candidates was set but not reached, surface the
    # gap. Users may want to raise --max-pulls (if collect_prs's cap was
    # binding) or lower --target-candidates (if the repo simply doesn't
    # have enough filter-passing PRs).
    if target_candidates and candidates_so_far < target_candidates:
        # If stop_event didn't fire, we processed every fetched PR — so
        # the cap on the listing phase (--max-pulls in collect_prs) is the
        # only thing that could have given us more.
        if not stop_event.is_set():
            yield_pct = (candidates_so_far / max(1, written)) * 100
            logger.warning(
                "Target unmet: %d/%d candidates after processing all %d "
                "available PRs (yield %.1f%% of built instances). "
                "Either this repo doesn't have %d filter-passing PRs in "
                "the merged window, or --max-pulls (used by collect_prs) "
                "was the binding constraint. Raise --max-pulls to widen "
                "the listing window, or lower --target-candidates.",
                candidates_so_far, target_candidates, len(pulls),
                yield_pct, target_candidates,
            )
        else:
            logger.warning(
                "Target unmet: %d/%d candidates after %d instances built. "
                "Stop event fired early — check earlier log lines for "
                "rate-limit pauses or max_instances cap.",
                candidates_so_far, target_candidates, written,
            )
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
    sleep_interval: int = 0,
    max_workers: int = 24,
    target_candidates: int = 0,
    **filter_kwargs,
) -> list[dict]:
    """Collect PRs, build instances (parallel), and filter — all in one call."""
    output_dir = Path(output_dir)
    repo_slug = repo.replace("/", "-")

    prs_path = collect_prs(repo, output_dir, max_pulls=max_pulls)
    insts_path = output_dir / "tasks" / f"{repo_slug}-insts.jsonl"
    build_instances(
        prs_path, insts_path,
        sleep_interval=sleep_interval,
        max_workers=max_workers,
        target_candidates=target_candidates,
        candidate_filter_kwargs=filter_kwargs,
    )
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
    parser.add_argument("--max-pulls", type=int, default=5000, help="Max PRs to fetch (default: 5000)")
    parser.add_argument("--sleep", type=int, default=0, help="Seconds between GitHub API calls per worker (default: 0 — concurrent fetches don't need per-call sleep)")
    parser.add_argument("--max-workers", type=int, default=24, help="Parallel build_instances workers (default: 24). GitHub authenticated quota is 5000/hr; the lower bound is fine up to ~50 concurrent before bursting matters.")
    parser.add_argument("--target-candidates", type=int, default=200, help="Stop fetching once this many candidates have passed filter (default: 200). Pass 0 to process all PRs in the prs file.")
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
            max_workers=args.max_workers,
            target_candidates=args.target_candidates,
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
