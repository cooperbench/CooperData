"""Check C, step 2: classify surviving mutants as real test gaps or gold-only behaviour.

A mutant that survives the hidden tests is a test gap only if the change it makes violates the spec.
If the mutated line implements something the spec never asks for (defensive code, an unspecified edge
case, a stray helper script in gold), surviving is expected. This asks an LLM judge, given the spec,
the gold patch and the mutation, which of these it is.

Labels:
  violates_spec  the mutated behaviour contradicts an explicit or clearly implied spec requirement
  beyond_spec    the spec does not determine the affected behaviour
  equivalent     the mutation does not change observable behaviour
  gold_junk      (no LLM) the mutated file is a new file gold adds outside the spec's "Files to modify"

Usage:
    python scripts/quality/judge_survivors.py --dataset dataset --mutation quality_reports/check_c/mutation \
        --subset train_d --max-kill-rate 0.5 --out quality_reports/check_c/survivor_judge [--limit N]
Needs MAGPIE_API_KEY. Resumable: mutants already in <out>/judgements.jsonl are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI

MODEL = "codex/gpt-6.1-sol"
BASE_URL = "https://codex.jurongcameron.pp.ua/v1"

PROMPT = """You are auditing a coding benchmark. A feature has a natural-language spec (what the solver sees) and a
reference implementation ("gold"). We changed one line of gold (a "mutant") and the hidden tests still pass.
Decide whether that change makes the implementation violate the spec.

## Spec
{spec}

## Gold patch
```diff
{gold}
```

## Mutation in {path}, line {line} of the patched file
before: {before}
after:  {after}

Answer with one JSON object and nothing else:
{{"label": "violates_spec" | "beyond_spec" | "equivalent",
  "requirement": "<the spec sentence the mutant breaks, quoted, or empty>",
  "reason": "<one or two sentences>"}}

- violates_spec: some input the spec covers (explicitly, or by clear implication from its examples) now behaves
  differently from what the spec requires. A solver following the spec would not write this.
- beyond_spec: the affected behaviour is not determined by the spec (gold's own choice, defensive code, an
  unspecified edge case or error path, logging, helper code).
- equivalent: no observable behaviour changes (dead code, redundant check, same result either way).
Judge against the spec, not against gold: gold may do more than the spec asks."""


def spec_files(spec: str) -> set[str]:
    m = re.search(r"\*\*Files to modify\*\*:\s*(.+)", spec)
    return {f.strip() for f in m.group(1).split(",")} if m else set()


def new_files(patch: str) -> set[str]:
    return set(re.findall(r"^diff --git a/\S+ b/(\S+)\nnew file mode", patch, re.M))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--mutation", type=Path, required=True)
    ap.add_argument("--subset", default=None)
    ap.add_argument("--max-kill-rate", type=float, default=0.5)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=0, help="judge at most N mutants (pilot)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    feats = None
    if args.subset:
        sub = json.loads((args.dataset / "subsets" / f"{args.subset}.json").read_text())
        feats = {f"{t['repo']}/task{t['task_id']}/feature{x}" for t in sub["tasks"] for p in t["pairs"] for x in p}

    jobs = []
    for sp in sorted(args.mutation.glob("*/*/*/summary.json")):
        s = json.loads(sp.read_text())
        if (feats is not None and s["feature"] not in feats) or s["kill_rate"] is None or s["kill_rate"] >= args.max_kill_rate:
            continue
        for line in (sp.parent / "mutants.jsonl").read_text().splitlines():
            m = json.loads(line)
            if m["verdict"] == "survived":
                jobs.append((s["feature"], m))

    args.out.mkdir(parents=True, exist_ok=True)
    out_path = args.out / "judgements.jsonl"
    done = set()
    if out_path.exists():
        done = {(j["feature"], j["id"]) for j in map(json.loads, out_path.read_text().splitlines())}
    jobs = [j for j in jobs if (j[0], j[1]["id"]) not in done]
    if args.limit:
        jobs = jobs[: args.limit]
    print(f"{len(jobs)} survivors to judge", flush=True)

    client = OpenAI(api_key=os.environ["MAGPIE_API_KEY"], base_url=BASE_URL, timeout=600)
    lock = threading.Lock()

    def judge(job):
        feature, m = job
        fdir = args.dataset / feature
        spec = (fdir / "feature.md").read_text()
        gold = (fdir / "feature.patch").read_text()
        rec = {"feature": feature, "id": m["id"], "op": m["op"], "path": m["path"], "line": m["line"],
               "before": m["before"], "after": m["after"]}
        if m["path"] in new_files(gold) and m["path"] not in spec_files(spec):
            rec |= {"label": "gold_junk", "requirement": "", "reason": "new file outside Files to modify"}
        else:
            text = ""
            for _ in range(3):
                try:
                    r = client.responses.create(
                        model=MODEL, reasoning={"effort": "medium"},
                        input=PROMPT.format(spec=spec, gold=gold[:30000], path=m["path"], line=m["line"],
                                            before=m["before"].strip(), after=m["after"].strip()),
                    )
                    text = r.output_text
                    rec |= json.loads(re.search(r"\{.*\}", text, re.S).group(0))
                    break
                except Exception as e:  # network error or unparsable answer: retry, then record it
                    rec |= {"label": "error", "requirement": "", "reason": f"{type(e).__name__}: {text[:200] or e}"}
        with lock, out_path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"{feature} #{m['id']} {rec['label']}", flush=True)

    with ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(judge, jobs))


if __name__ == "__main__":
    main()
