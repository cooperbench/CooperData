"""Check B: LLM judge for spec / gold / test alignment of one CooperBench-format feature.

The rubric follows CooperBench's dataset/SPEC_AUDIT.md: could a supremely capable engineer, given ONLY
feature.md and the repository at the base commit, arrive at every behaviour the hidden tests assert?
On top of that it checks the other two directions the user asked for: the gold patch implements what
the spec says (no missing / extra functionality), and the tests discriminate correct from incorrect
implementations (no over-tight, wrong or vacuous assertions).

Each feature gets two headless `claude -p` calls in --restricted mode (Read/Grep/Glob only):

  1. judge   sees feature.md, feature.patch, tests.patch, hint.md, the other features' specs in the
             task, per-test base/gold status (if known) and the base-commit checkout. Returns the
             requirement / behaviour / assertion inventories, issues with evidence, and a verdict.
  2. leak    for every proposed feature.md amendment: sees feature.md, tests.patch and the checkout but
             NOT feature.patch, and decides whether the sentence could have been written without the
             reference implementation (CooperBench's definition of a leak).

Usage:
    python scripts/quality/judge_spec.py --task-dir dataset/flask_task/task5526 --feature 2 --out <dir>
    python scripts/quality/judge_spec.py --task-dir <CooperBench>/dataset/pillow_task/task290 --feature 5 --out <dir>

Outputs <out>/<repo_task>/<task>/feature<N>/: input/ (what the judge saw), judge.json, leak.json, report.md,
{judge,leak}_actions.json (per-round tool calls + tokens), meta.json (cost/usage), transcript_*.jsonl (raw stream).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

CACHE = Path.home() / ".cache" / "cooperdata" / "repos"

ASSERTION_CLASSES = ["derivable", "stated", "arbitrary_unstated", "over_tight", "wrong", "vacuous"]
ISSUE_TYPES = [
    "spec_missing",            # gold behaviour asserted by tests, not stated and not derivable from feature.md
    "spec_extra",              # feature.md requires something gold does not implement
    "untested_requirement",    # feature.md requirement no assertion checks
    "gold_scope_creep",        # gold changes observable behaviour feature.md never asks for
    "over_tight_test",         # assertion pins an implementation detail a correct solution may differ on
    "wrong_test",              # assertion is computed wrongly / contradicts the spec
    "vacuous_test",            # assertion cannot fail for any implementation (passes on base, tautology)
    "cross_feature_conflict",  # this feature's spec/tests contradict another feature in the same task
    "leak_in_spec",            # feature.md names internal mechanisms / where the bug is
    "hint_mismatch",           # hint.md disagrees with feature.md or gold
    "hygiene",                 # scratch files in gold, tests.patch deletes/weakens existing tests, ...
]
VERDICTS = ["OK", "SPEC", "TEST", "GOLD", "DROP"]

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["requirements", "behaviours", "assertions", "issues", "verdict", "summary"],
    "properties": {
        "requirements": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "quote", "kind", "gold_implements", "tested_by"],
            "properties": {
                "id": {"type": "string", "description": "R1, R2, ..."},
                "quote": {"type": "string", "description": "verbatim (or near-verbatim) sentence from feature.md"},
                "kind": {"type": "string", "enum": ["api_name", "signature", "behaviour", "default", "error_type",
                                                     "error_message", "ordering", "output_format", "other"]},
                "gold_implements": {"type": "string", "enum": ["yes", "partial", "no"]},
                "tested_by": {"type": "array", "items": {"type": "string"}, "description": "assertion ids"},
            }}},
        "behaviours": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "description", "public", "where", "in_spec", "tested_by"],
            "properties": {
                "id": {"type": "string", "description": "B1, B2, ..."},
                "description": {"type": "string"},
                "public": {"type": "boolean", "description": "observable at a public boundary (vs internal refactor)"},
                "where": {"type": "string", "description": "file + function in feature.patch"},
                "in_spec": {"type": "array", "items": {"type": "string"}, "description": "requirement ids"},
                "tested_by": {"type": "array", "items": {"type": "string"}},
            }}},
        "assertions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "test", "location", "checks", "discriminating", "class", "reason", "counterexample"],
            "properties": {
                "id": {"type": "string", "description": "A1, A2, ..."},
                "test": {"type": "string", "description": "test function name"},
                "location": {"type": "string", "description": "file and approximate line in tests.patch"},
                "checks": {"type": "string", "description": "what the assertion requires, concretely"},
                "discriminating": {"type": "string", "enum": ["yes", "no", "unknown"],
                                   "description": "would it fail on the unmodified base?"},
                "class": {"type": "string", "enum": ASSERTION_CLASSES},
                "reason": {"type": "string", "description": "why this class; quote feature.md or say it is absent"},
                "counterexample": {"type": "string", "description": "REQUIRED for arbitrary_unstated / over_tight: a "
                                   "concrete implementation that satisfies feature.md yet fails this assertion. "
                                   "Empty string otherwise."},
            }}},
        "issues": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["type", "severity", "description", "evidence", "fix_target", "fix"],
            "properties": {
                "type": {"type": "string", "enum": ISSUE_TYPES},
                "severity": {"type": "string", "enum": ["blocker", "major", "minor"]},
                "description": {"type": "string"},
                "evidence": {"type": "string", "description": "assertion/requirement/behaviour ids plus quotes"},
                "fix_target": {"type": "string", "enum": ["feature.md", "tests.patch", "feature.patch", "drop", "none"]},
                "fix": {"type": "string", "description": "the minimal edit: for feature.md the exact sentence(s) "
                        "to add or replace; for tests.patch which assertion to relax and how"},
            }}},
        "verdict": {"type": "string", "enum": VERDICTS},
        "summary": {"type": "string", "description": "2-4 sentences"},
    },
}

LEAK_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["amendments"],
    "properties": {"amendments": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["index", "leaks", "reason", "suggested_rewrite"],
        "properties": {
            "index": {"type": "integer"},
            "leaks": {"type": "boolean"},
            "reason": {"type": "string"},
            "suggested_rewrite": {"type": "string", "description": "a leak-free version, or empty if it does not leak"},
        }}}},
}

JUDGE_SYSTEM = """You audit one feature of a CooperBench-style coding benchmark. In the benchmark, a coding agent \
sees ONLY feature.md and the repository at the base commit. Its patch is graded by hidden tests (tests.patch). \
feature.patch is the reference ("gold") implementation, which must pass the tests.

A feature is sound when all three hold:
1. Spec <-> gold: feature.md asks for exactly what feature.patch implements -- no missing functionality \
(gold does observable things the spec never asks for and the tests check) and no extra functionality \
(spec requires things gold does not do).
2. Spec -> tests: a supremely capable engineer given only feature.md and the repo could arrive at every \
behaviour the tests assert.
3. Tests discriminate: any correct implementation of feature.md passes; incorrect ones (including doing nothing) fail.

Classify every assertion in tests.patch (an `assert`, `pytest.raises`, `assert_eq!`, `t.Errorf` check, \
`expect(...)`, or a parametrize case -- group trivially repeated ones):
- derivable: a perfect reasoner reaches it from what feature.md says plus ordinary engineering judgement \
and the repo's existing conventions (look them up in the checkout before deciding).
- stated: feature.md states it explicitly.
- arbitrary_unstated: it pins an identifier, a literal message, an exact format, or one of several defensible \
designs, and feature.md does not state it. Fix by stating it in feature.md as a contract.
- over_tight: it checks an implementation detail (private attribute, internal call, a mock of an internal, \
exact float, incidental ordering) that a correct solution may legitimately do differently. Fix in tests.patch.
- wrong: it is computed incorrectly or contradicts the spec. Fix in tests.patch.
- vacuous: no implementation can fail it (passes on the unmodified base, tautology). Pre-existing \
regression tests that are meant to keep passing are NOT vacuous -- mark them derivable/stated and \
discriminating=no.

The line between a fix and a leak (CooperBench SPEC_AUDIT): a feature.md amendment may state observable \
behaviour at a public boundary -- names, signatures, messages, accepted inputs, ordering guarantees. It must \
not name internal mechanisms, say which call will raise, or say where the bug is. A statement leaks if it \
could not have been written without seeing the reference implementation. Prefer amending feature.md over \
tests.patch (deleting an assertion shrinks what is measured). feature.patch is changed only for real bugs \
or files unrelated to the feature (scratch files, unrelated refactors).

Evidence discipline -- this is what keeps the audit useful:
- Every arbitrary_unstated / over_tight assertion MUST come with a concrete counterexample: an \
implementation that satisfies feature.md as written but fails the assertion. If you cannot write one, \
the assertion is derivable. "The spec does not mention X" alone is not enough.
- Quote feature.md when you say something is stated; say "absent" when it is not.
- Read the base-commit source around every hunk before judging derivability (existing names, messages, \
patterns in neighbouring code). Do not guess.
- Do not report style nits. Report an issue only if it changes whether a correct agent would pass or an \
incorrect one would fail, or if the spec and gold disagree.

cross_feature_conflict is ONLY for pairs no merged tree can satisfy: this feature's tests and a sibling's tests \
demand contradictory observable behaviour for the same input (e.g. the same key must map to "F543" here and "F545" \
there). Overlap is NOT an issue -- siblings that ask for the same function, declare the same alias, edit the same \
code, or where one subsumes another are coordinable by two cooperating agents and are what the benchmark trains. \
Do not report them.

Severity: blocker = a correct-by-spec implementation fails, or an incorrect one passes the whole suite; \
major = a real but narrower gap (one assertion unknowable, one requirement untested); minor = worth \
noting, no grading impact.

Verdict: OK if no blocker/major issues. Otherwise the single most important fix target: SPEC (amend \
feature.md), TEST (amend tests.patch), GOLD (amend feature.patch), DROP (feature cannot be repaired \
minimally, e.g. no testable behaviour)."""

LEAK_SYSTEM = """You review proposed amendments to feature.md, the only description a coding agent sees for a \
benchmark task. You have feature.md, the hidden tests (tests.patch) and the repository at the base commit. \
You do NOT have the reference implementation -- on purpose.

For each amendment decide whether it LEAKS: it leaks if it could not have been written without seeing the \
reference implementation -- it names internal mechanisms or helper functions the agent would have to \
invent, says which internal call will raise, or says where in the code the change goes. It does NOT leak if \
it states observable behaviour at a public boundary: names and signatures of public API, exact messages, \
accepted inputs, defaults, ordering guarantees -- the things the tests check from outside. If it leaks, \
give a rewrite that keeps the contract and drops the mechanism."""


def sh(*cmd, cwd=None, check=True):
    return subprocess.run(cmd, cwd=cwd, check=check, capture_output=True, text=True).stdout


def resolve_base(task_dir: Path) -> tuple[str, str]:
    """(clone_url, base_commit) from the task's Dockerfile or setup.sh."""
    text = ""
    for name in ("Dockerfile", "setup.sh"):
        p = task_dir / name
        if p.exists():
            text += p.read_text() + "\n"
    url = re.search(r"https://github\.com/[\w.-]+/[\w.-]+?(?:\.git)?(?=[\s\"']|$)", text, re.M)
    sha = re.search(r"\b[0-9a-f]{40}\b", text)
    if not (url and sha):
        sys.exit(f"cannot find clone URL / base commit in {task_dir}/Dockerfile or setup.sh")
    return url.group(0), sha.group(0)


def checkout(url: str, sha: str) -> Path:
    """Blobless bare clone cached per repo, detached worktree cached per commit."""
    slug = re.sub(r"\.git$", "", url.rstrip("/")).split("github.com/")[1].replace("/", "__")
    bare = CACHE / f"{slug}.git"
    wt = CACHE / "worktrees" / f"{slug}-{sha[:12]}"
    if wt.exists():
        return wt
    CACHE.mkdir(parents=True, exist_ok=True)
    if not bare.exists():
        sh("git", "clone", "--bare", "--filter=blob:none", "-q", url, str(bare))
    if subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=bare).returncode != 0:
        sh("git", "fetch", "-q", "origin", sha, cwd=bare)
    wt.parent.mkdir(parents=True, exist_ok=True)
    sh("git", "worktree", "add", "-q", "--detach", str(wt), sha, cwd=bare)
    return wt


def test_status(task_dir: Path, fid: int) -> dict | None:
    """Per-test base(noop)/gold status from a CooperData verification.json, if present."""
    vf = task_dir / "verification.json"
    if not vf.exists():
        return None
    v = json.loads(vf.read_text())
    for f in v.get("features", []):
        if f.get("feature_id") == fid:
            exp = f.get("expected_tests", [])
            ns = f.get("noop", {}).get("parsed", {}).get("statuses", {})
            os_ = f.get("oracle", {}).get("parsed", {}).get("statuses", {})
            pick = lambda st: {k: s for k, s in st.items() if any(e in k for e in exp)}
            return {"expected_tests": exp, "on_base": pick(ns), "with_gold": pick(os_)}
    return None


def build_case(task_dir: Path, fid: int, case: Path, with_gold: bool) -> list[str]:
    if case.exists():
        shutil.rmtree(case)
    case.mkdir(parents=True)
    fdir = task_dir / f"feature{fid}"
    files = ["feature.md", "tests.patch"] + (["feature.patch", "hint.md"] if with_gold else [])
    present = []
    for name in files:
        if (fdir / name).exists():
            shutil.copy(fdir / name, case / name)
            present.append(name)
    others = sorted((p for p in task_dir.glob("feature*") if p.is_dir() and p.name != fdir.name
                     and (p / "feature.md").exists()), key=lambda p: int(p.name[7:]))
    if others:
        (case / "other_features").mkdir()
        for p in others:
            shutil.copy(p / "feature.md", case / "other_features" / f"{p.name}.md")
        present.append("other_features/")
    st = test_status(task_dir, fid) if with_gold else None
    if st:
        (case / "test_status.json").write_text(json.dumps(st, indent=1))
        present.append("test_status.json")
    return present


def run_claude(prompt: str, system: str, schema: dict, cwd: Path, repo: Path, model: str, budget: float,
               transcript: Path) -> dict:
    """Run one headless claude call; the full event stream is saved to `transcript` (JSONL)."""
    cmd = ["claude", "-p", prompt, "--system-prompt", system, "--restricted",
           "--tools", "Read,Grep,Glob", "--allowedTools", "Read,Grep,Glob", "--strict-mcp-config",
           "--add-dir", str(repo), "--no-session-persistence", "--model", model,
           "--output-format", "stream-json", "--verbose",
           "--json-schema", json.dumps(schema), "--max-budget-usd", str(budget)]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    transcript.write_text(p.stdout)
    events = [json.loads(l) for l in p.stdout.splitlines() if l.strip().startswith("{")]
    out = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if out is None:
        sys.exit(f"claude failed (exit {p.returncode}):\n{p.stderr[-2000:]}\n{p.stdout[-2000:]}")
    out["_wall_s"] = round(time.time() - t0, 1)
    out["_actions"] = summarize_actions(events, repo)
    out["_rate_limit"] = rate_limit_of(events)
    if out.get("is_error") or out.get("structured_output") is None:
        sys.exit(f"claude returned no structured output: {json.dumps(out)[:2000]}")
    return out


def rate_limit_of(events: list[dict]) -> dict | None:
    """Latest subscription usage reported in the stream: max utilization over all windows (0-1)."""
    info = next((e["rate_limit_info"] for e in reversed(events) if e.get("type") == "rate_limit_event"), None)
    if not info:
        return None
    w = info.get("unifiedWindows") or {}
    return {"utilization": max((v.get("utilization") or 0) for v in w.values()) if w else None,
            "windows": {k: v.get("utilization") for k, v in w.items()},
            "resets_at": info.get("resetsAt"), "status": info.get("status")}


def summarize_actions(events: list[dict], repo: Path) -> list[dict]:
    """One row per assistant turn: tool calls made, and that turn's token usage."""
    rows, results = [], {}
    for e in events:
        if e.get("type") == "user":
            for c in e.get("message", {}).get("content", []) or []:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    body = c.get("content")
                    text = body if isinstance(body, str) else "".join(x.get("text", "") for x in body or [] if isinstance(x, dict))
                    results[c.get("tool_use_id")] = len(text)
    for e in events:
        if e.get("type") != "assistant":
            continue
        msg = e.get("message", {})
        calls = []
        for c in msg.get("content", []) or []:
            if c.get("type") == "tool_use":
                inp = {k: (str(v).replace(str(repo), "<repo>")) for k, v in (c.get("input") or {}).items()}
                calls.append(dict(tool=c["name"], input=inp, result_chars=results.get(c.get("id"))))
            elif c.get("type") == "text" and c.get("text", "").strip():
                calls.append(dict(tool="(text)", input={"chars": len(c["text"])}, result_chars=None))
            elif c.get("type") == "thinking":
                calls.append(dict(tool="(thinking)", input={}, result_chars=None))
        u = msg.get("usage", {})
        rows.append(dict(msg_id=msg.get("id"), calls=calls, usage={k: u.get(k, 0) for k in
                    ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}))
    # the stream emits one event per content block; merge blocks of the same API message
    merged: dict[str, dict] = {}
    for r in rows:
        m = merged.setdefault(r["msg_id"], dict(calls=[], usage=r["usage"]))
        m["calls"] += r["calls"]
        m["usage"] = r["usage"]
    return list(merged.values())


def usage_of(raw: dict) -> dict:
    u = raw.get("usage", {})
    return {"cost_usd": raw.get("total_cost_usd"), "wall_s": raw.get("_wall_s"), "num_turns": raw.get("num_turns"),
            "api_rounds": len(raw.get("_actions", [])),
            "tool_calls": sum(1 for r in raw.get("_actions", []) for c in r["calls"] if not c["tool"].startswith("(")),
            **{k: u.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")},
            "thinking_tokens": (u.get("output_tokens_details") or {}).get("thinking_tokens"),
            "rate_limit": raw.get("_rate_limit")}


def render(task_label: str, j: dict, leak: dict | None, cost: float) -> str:
    L = [f"# {task_label}", "", f"**Verdict: {j['verdict']}** — {j['summary']}", "", f"_judge cost ${cost:.2f}_", ""]
    if j["issues"]:
        L += ["## Issues", "", "| # | type | severity | description | fix → |", "|---|---|---|---|---|"]
        for i, x in enumerate(j["issues"]):
            L.append(f"| {i} | {x['type']} | {x['severity']} | {x['description']} | `{x['fix_target']}` |")
        L.append("")
        for i, x in enumerate(j["issues"]):
            L += [f"**Issue {i} evidence**: {x['evidence']}", "", f"**Issue {i} fix**: {x['fix']}", ""]
    if leak:
        L += ["## Leak check on feature.md amendments", ""]
        for a in leak["amendments"]:
            L.append(f"- issue {a['index']}: {'**LEAKS**' if a['leaks'] else 'no leak'} — {a['reason']}"
                     + (f"  \n  rewrite: {a['suggested_rewrite']}" if a["suggested_rewrite"] else ""))
        L.append("")
    L += ["## Requirements (feature.md)", "", "| id | kind | gold | tested by | quote |", "|---|---|---|---|---|"]
    for r in j["requirements"]:
        L.append(f"| {r['id']} | {r['kind']} | {r['gold_implements']} | {', '.join(r['tested_by']) or '—'} | {r['quote']} |")
    L += ["", "## Gold behaviours (feature.patch)", "", "| id | public | in spec | tested by | description |", "|---|---|---|---|---|"]
    for b in j["behaviours"]:
        L.append(f"| {b['id']} | {'yes' if b['public'] else 'no'} | {', '.join(b['in_spec']) or '—'} | "
                 f"{', '.join(b['tested_by']) or '—'} | {b['description']} ({b['where']}) |")
    L += ["", "## Assertions (tests.patch)", "", "| id | test | class | discr. | checks | reason / counterexample |",
          "|---|---|---|---|---|---|"]
    for a in j["assertions"]:
        why = a["reason"] + (f" **Counterexample:** {a['counterexample']}" if a["counterexample"] else "")
        L.append(f"| {a['id']} | `{a['test']}` | {a['class']} | {a['discriminating']} | {a['checks']} | {why} |")
    return "\n".join(L).replace("\n\n\n", "\n\n") + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-dir", type=Path, required=True)
    ap.add_argument("--feature", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--repo-dir", type=Path, help="checkout at the base commit (default: clone + cache)")
    ap.add_argument("--model", default="opus")
    ap.add_argument("--budget", type=float, default=5.0, help="max USD per claude call")
    a = ap.parse_args()

    task_dir = a.task_dir.resolve()
    label = f"{task_dir.parent.name}/{task_dir.name}/feature{a.feature}"
    out = (a.out / label).resolve()
    out.mkdir(parents=True, exist_ok=True)
    repo = a.repo_dir.resolve() if a.repo_dir else checkout(*resolve_base(task_dir))
    print(f"[judge] {label}  repo={repo}", file=sys.stderr)

    case = out / "input"
    present = build_case(task_dir, a.feature, case, with_gold=True)
    prompt = (f"Audit this feature. Files in the current directory: {', '.join(present)}. "
              f"The repository at the base commit (gold NOT applied) is at {repo} -- read the code around "
              f"every hunk of feature.patch and tests.patch there. "
              + ("test_status.json gives each expected test's status on the unmodified base and with gold. "
                 if "test_status.json" in present else "No per-test run data is available for this feature. ")
              + "Fill every inventory completely, then the issues and the verdict.")
    raw = run_claude(prompt, JUDGE_SYSTEM, SCHEMA, case, repo, a.model, a.budget, out / "transcript_judge.jsonl")
    j = raw["structured_output"]
    (out / "judge.json").write_text(json.dumps(j, indent=1))
    (out / "judge_actions.json").write_text(json.dumps(raw["_actions"], indent=1))
    cost = raw.get("total_cost_usd", 0.0)
    meta = {"feature": label, "repo": str(repo), "model": a.model, "judge": usage_of(raw)}

    leak = None
    amends = [(i, x) for i, x in enumerate(j["issues"]) if x["fix_target"] == "feature.md"]
    if amends:
        lcase = out / "leak_input"
        lpresent = build_case(task_dir, a.feature, lcase, with_gold=False)
        (lcase / "amendments.json").write_text(json.dumps([{"index": i, "issue": x["description"], "amendment": x["fix"]}
                                                           for i, x in amends], indent=1))
        lraw = run_claude(f"Files here: {', '.join(lpresent)}, amendments.json. Repository at base: {repo}. "
                          f"Judge every amendment in amendments.json (use its index).",
                          LEAK_SYSTEM, LEAK_SCHEMA, lcase, repo, a.model, a.budget, out / "transcript_leak.jsonl")
        leak = lraw["structured_output"]
        (out / "leak.json").write_text(json.dumps(leak, indent=1))
        (out / "leak_actions.json").write_text(json.dumps(lraw["_actions"], indent=1))
        cost += lraw.get("total_cost_usd", 0.0)
        meta["leak"] = usage_of(lraw)

    meta["cost_usd"] = round(cost, 4)
    rl = (lraw if leak else raw).get("_rate_limit") or raw.get("_rate_limit") or {}
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    (out / "report.md").write_text(render(label, j, leak, cost))
    sev = [x["severity"] for x in j["issues"]]
    print(json.dumps({"feature": label, "verdict": j["verdict"], "blocker": sev.count("blocker"),
                      "major": sev.count("major"), "minor": sev.count("minor"),
                      "leaks": sum(x["leaks"] for x in leak["amendments"]) if leak else 0,
                      "cost_usd": round(cost, 3), "usage": rl.get("utilization"), "resets_at": rl.get("resets_at"),
                      "report": str(out / "report.md")}))


if __name__ == "__main__":
    main()
