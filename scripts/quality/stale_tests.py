"""Find pairs where one feature's suite runs a base test that its sibling deliberately changes.

When feature X's spec changes existing behaviour, X's tests.patch edits the base test that
covered it. If sibling Y's runner also selects that test, Y runs the *old* version, which any
correct merged tree fails. This reproduces each task's real test selection (see the modes
below) and reports every (X -> Y) where Y would run a base test X modifies but Y does not.

Usage:
    python3 scripts/quality/stale_tests.py --dataset dataset --subset train_d \
        --image-env quality_reports/check_e/image_env --out quality_reports/check_e/stale_tests.json

``--image-env`` holds one ``<repo>__task<id>.txt`` per task with the image's
/etc/cooperdata/test_cmd and env.sh; tasks without them select tests in their runner.sh.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
from collections import defaultdict
from pathlib import Path

# Test selection modes, one per distinct scoping rule found in the dataset's runners.
FILES_PLUS = "files(+++ b/)"  # pytest/vitest on every file in the patch's +++ headers
FILES_DIFF = "files(diff --git)"  # same, from diff --git headers
GO_PLUS_EXACT = "go -run ^(names)$ from +func"
GO_PLUS_REGEX = "go -run names from +func (unanchored)"
GO_ANY_REGEX = "go -run names from any 'func Test' line (unanchored)"
RUST_SUBSTR = "cargo test name substrings"
FULL = "full suite"

DEF_RE = {
    "py": re.compile(r"^\s*(?:async\s+)?def\s+(\w+)"),
    "go": re.compile(r"^func\s+(?:\([^)]*\)\s*)?(\w+)"),
    "rs": re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)"),
    "js": re.compile(r"""^\s*(?:it|test)(?:\.\w+)?\s*\(\s*(['"`])(.+?)\1"""),
}


def lang_of(path: str) -> str:
    ext = Path(path).suffix
    return {".py": "py", ".go": "go", ".rs": "rs"}.get(ext, "js")


def selection_mode(task_dir: Path, image_env: Path) -> str:
    env = image_env / f"{task_dir.parent.name}__{task_dir.name}.txt"
    text = env.read_text() if env.exists() else ""
    if "__scoped_test_cmd" in text:
        if "func" in text:
            return GO_PLUS_EXACT
        if "cargo" in text:
            return RUST_SUBSTR
        return FILES_PLUS
    runner = (task_dir / "runner.sh").read_text()
    if "NEW_FUNCS" in runner:
        if "fn[[:space:]]" in runner:
            return RUST_SUBSTR
        return GO_PLUS_REGEX if r"^\+[[:space:]]*func" in runner else GO_ANY_REGEX
    if "TEST_FILES=$(grep '^diff --git" in runner:
        return FILES_DIFF
    if "TEST_FILES=$(grep '^+++ b/'" in runner:
        return FILES_PLUS
    return FULL


def parse_patch(text: str) -> list[dict]:
    """Split a unified diff into files, each with hunks of (tag, line) and the hunk's header context."""
    files: list[dict] = []
    cur = None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            m = re.match(r"diff --git a/(\S+) b/(\S+)", line)
            cur = {"a": m.group(1), "b": m.group(2), "plus_header": None, "hunks": []}
            files.append(cur)
        elif cur is None:
            continue
        elif line.startswith("+++ "):
            cur["plus_header"] = line[4:].removeprefix("b/") if line[4:] != "/dev/null" else None
        elif line.startswith("--- "):
            continue
        elif line.startswith("@@"):
            cur["hunks"].append({"ctx": line.split("@@", 2)[-1].strip(), "lines": []})
        elif cur["hunks"] and line[:1] in " +-":
            cur["hunks"][-1]["lines"].append((line[:1], line[1:]))
    return files


def modified_base_tests(files: list[dict]) -> dict[tuple[str, str], list[str]]:
    """(file, test name) -> removed lines, for every existing test whose old lines this patch deletes."""
    out: dict[tuple[str, str], list[str]] = defaultdict(list)
    for f in files:
        lang = lang_of(f["a"])
        rx = DEF_RE[lang]
        for h in f["hunks"]:
            m = rx.match(h["ctx"])
            name = (m.group(m.lastindex) if m else None) or "?"
            for tag, text in h["lines"]:
                if tag == "+":
                    continue  # walk the old side only
                m = rx.match(text)
                if m:
                    name = m.group(m.lastindex)
                if tag == "-" and text.strip():
                    out[(f["a"], name)].append(text.strip())
    return out


def selection(files: list[dict], raw: str, mode: str):
    """What the runner selects for this tests.patch: a set of files, or name patterns."""
    if mode == FILES_PLUS:
        return {"files": {f["plus_header"] for f in files if f["plus_header"]}}
    if mode == FILES_DIFF:
        return {"files": {f["a"] for f in files}}
    if mode == GO_PLUS_EXACT:
        return {"exact": set(re.findall(r"(?m)^\+\s*func\s+((?:Test|Benchmark)\w+)", raw))}
    if mode == GO_PLUS_REGEX:
        return {"regex": set(re.findall(r"(?m)^\+[ \t]*func[ \t]+(Test\w+)", raw))}
    if mode == GO_ANY_REGEX:
        return {"regex": set(re.findall(r"func (Test\w*)", raw))}
    if mode == RUST_SUBSTR:
        return {"substr": set(re.findall(r"(?m)^\+[ \t]*fn[ \t]+(test\w*)", raw))}
    return {"all": True}


def selects(sel: dict, path: str, name: str) -> bool:
    if sel.get("all"):
        return True
    if "files" in sel:
        return path in sel["files"]
    if "exact" in sel:
        return name in sel["exact"]
    if "regex" in sel:
        return any(re.search(p, name) for p in sel["regex"])
    return any(s in name for s in sel["substr"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--subset", default=None, help="subset name under <dataset>/subsets; default: all pairs")
    ap.add_argument("--image-env", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    if args.subset:
        sub = json.loads((args.dataset / "subsets" / f"{args.subset}.json").read_text())
        pairs = [(t["repo"], int(t["task_id"]), tuple(p)) for t in sub["tasks"] for p in t["pairs"]]
    else:
        pairs = []
        for task_dir in sorted(args.dataset.glob("*_task/task*")):
            fids = sorted(int(p.name[7:]) for p in task_dir.glob("feature*"))
            pairs += [(task_dir.parent.name, int(task_dir.name[4:]), p) for p in itertools.combinations(fids, 2)]

    cache: dict = {}

    def feature(repo: str, task: int, fid: int):
        key = (repo, task, fid)
        if key not in cache:
            task_dir = args.dataset / repo / f"task{task}"
            raw = (task_dir / f"feature{fid}" / "tests.patch").read_text()
            files = parse_patch(raw)
            mode = selection_mode(task_dir, args.image_env)
            cache[key] = {"mode": mode, "sel": selection(files, raw, mode), "mods": modified_base_tests(files)}
        return cache[key]

    findings = []
    for repo, task, (a, b) in pairs:
        for x, y in ((a, b), (b, a)):
            fx, fy = feature(repo, task, x), feature(repo, task, y)
            for (path, name), removed in fx["mods"].items():
                if not selects(fy["sel"], path, name):
                    continue
                y_removed = fy["mods"].get((path, name), [])
                if set(removed) <= set(y_removed):
                    continue  # Y carries the same edit, so it runs the new version
                findings.append(
                    {
                        "pair": f"{repo}/{task}/f{a}-f{b}",
                        "changed_by": x,
                        "stale_in": y,
                        "file": path,
                        "test": name,
                        "mode": fy["mode"],
                        "y_also_edits": bool(y_removed),
                        "removed": removed[:6],
                    }
                )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(findings, indent=1))
    by_pair = defaultdict(list)
    for f in findings:
        by_pair[f["pair"]].append(f)
    print(f"{len(pairs)} pairs scanned, {len(by_pair)} flagged, {len(findings)} findings -> {args.out}")
    for pair, fs in sorted(by_pair.items()):
        tests = sorted({f"f{f['changed_by']}->f{f['stale_in']} {f['file']}::{f['test']}" for f in fs})
        print(f"  {pair}: " + "; ".join(tests[:4]) + (f" (+{len(tests) - 4})" if len(tests) > 4 else ""))


if __name__ == "__main__":
    main()
