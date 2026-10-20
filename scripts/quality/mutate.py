"""Check C, step 1: mutation testing of every feature's hidden tests.

For each feature, mutants are generated from the lines gold (feature.patch) ADDS to non-test source files,
applied to base + gold, and graded exactly like an agent patch (CooperBench harness semantics, the task
image's own runner.sh, the feature's current tests.patch). A mutant is

  killed     tests fail with at least one test executed        -> the tests caught the bug
  stillborn  nothing passed AND the output shows a compile / import / collection error
             -> says nothing about assertion strength
  survived   graded as a pass                                    -> the tests did not notice the change

Operators (line-local, language-aware): delete a statement, return an empty value, flip a comparison,
swap and/or, negate a condition, flip a boolean literal, perturb an integer literal, perturb a string literal.
At most --max-mutants per feature, chosen round-robin across operators so every kind is represented.

No LLM is involved. Survivors are written out for a later triage step (some are equivalent mutants).

Usage:
    python scripts/quality/mutate.py --dataset dataset --out quality_reports/check_c/mutation [--workers 6] [--only repo_task/taskN ...]
Resumable: features with a summary.json are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_gradeability_docker import filter_test_files  # noqa: E402
from check_gradeability_static import is_test_path  # noqa: E402
from fix_feature import CACHE, Container, bare_of, diff_vs_base, make_tree, remove_tree  # noqa: E402
from judge_spec import resolve_base  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("COOPERBENCH_IMAGE_OVERRIDES", str(ROOT / "quality_reports/check_a/image_fixes/image_overrides.json"))
NONSRC = re.compile(r"\.(md|rst|txt|toml|cfg|json|lock|ya?ml|ini|tmpl|sh)$|CHANGE|ChangeLog|(^|/)docs?/", re.I)
LANG = {".py": "py", ".go": "go", ".js": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".rs": "rs"}
LOCK = threading.Lock()
# the mutant never reached an assertion: the module does not import / the package does not compile
STILLBORN = re.compile(r"ERROR collecting|SyntaxError|IndentationError|TabError|build failed|could not compile|"
                       r"error\[E\d+\]|syntax error|expected .* found|Unexpected token", re.I)

# comparison flips: applied to the first match on the line only
CMP = [(r"(?<![=!<>])==(?!=)", "!="), (r"!=(?!=)", "=="), (r"===", "!=="), (r"!==", "==="),
       (r"(?<![<>=!])<=(?!=)", ">"), (r"(?<![<>=!])>=(?!=)", "<"), (r"(?<![<>=\-!])<(?![<=])", ">="), (r"(?<![<>=\-])>(?![>=])", "<=")]


def added_lines(patch: str):
    """(path, new_lineno, text) for every added line in non-test source files."""
    out, cur, new = [], None, 0
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            m = re.search(r" b/(\S+)", line)
            cur = m.group(1) if m else None
        elif line.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
            new = int(m.group(1)) if m else 0
        elif line.startswith("+++") or line.startswith("---"):
            continue
        elif line.startswith("+"):
            if cur and not is_test_path(cur) and not NONSRC.search(cur) and Path(cur).suffix in LANG:
                out.append((cur, new, line[1:]))
            new += 1
        elif line.startswith(" ") or line == "":
            new += 1
    return out


def line_info(lang: str, source: str) -> dict[int, dict]:
    """Per physical line: skip (inside a string/docstring/comment block) and cont (continuation of a
    multi-line statement, where deleting the line would only produce a syntax error)."""
    n = source.count("\n") + 1
    info = {i: {"skip": False, "cont": False} for i in range(1, n + 1)}
    if lang == "py":
        import io
        import tokenize
        try:
            toks = list(tokenize.generate_tokens(io.StringIO(source).readline))
        except (tokenize.TokenError, IndentationError, SyntaxError):
            return info
        logical = []
        for t in toks:
            if t.type == tokenize.STRING and t.end[0] > t.start[0]:
                for r in range(t.start[0] + 1, t.end[0] + 1):
                    info.setdefault(r, {"skip": False, "cont": False})["skip"] = True
            if t.type in (tokenize.NEWLINE, tokenize.ENDMARKER):
                if logical:
                    first, last = logical[0].start[0], logical[-1].end[0]
                    if logical[0].type == tokenize.STRING:  # docstring / bare string statement
                        for r in range(first, last + 1):
                            info.setdefault(r, {"skip": False, "cont": False})["skip"] = True
                    for r in range(first + 1, last + 1):
                        info.setdefault(r, {"skip": False, "cont": False})["cont"] = True
                logical = []
            elif t.type not in (tokenize.NL, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING):
                logical.append(t)
        return info
    in_block, in_tick, depth = False, False, 0
    for i, line in enumerate(source.split("\n"), 1):
        info[i]["skip"] = in_block or in_tick
        info[i]["cont"] = depth > 0
        j = 0
        while j < len(line):
            two = line[j:j + 2]
            if in_block:
                if two == "*/":
                    in_block, j = False, j + 2
                    continue
            elif in_tick:
                if line[j] == "`":
                    in_tick = False
            elif two == "//":
                break
            elif two == "/*":
                in_block, j = True, j + 2
                continue
            elif line[j] == "`":
                in_tick = True
            elif line[j] in "\"'":
                q, j = line[j], j + 1
                while j < len(line) and line[j] != q:
                    j += 2 if line[j] == "\\" else 1
            elif line[j] in "([":
                depth += 1
            elif line[j] in ")]":
                depth = max(0, depth - 1)
            j += 1
        if in_block or in_tick:
            info[i]["skip"] = True
    return info


def is_comment(lang, s):
    s = s.strip()
    return (not s or s.startswith("#") if lang == "py" else not s or s.startswith("//") or s.startswith("/*") or s.startswith("*"))


def strip_strings(s):
    return re.sub(r"(\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`[^`]*`)", lambda m: "\0" * len(m.group(0)), s)


def mutations(lang: str, text: str, next_text: str | None):
    """Yield (operator, new_line) for one added source line."""
    s = text.strip()
    if is_comment(lang, text) or re.match(r"(import|from|package|use|export\s+\*|require\()\b", s):
        return
    indent = text[: len(text) - len(text.lstrip())]
    code = strip_strings(text)  # operators never touch characters inside string literals
    # statement deletion / empty return
    if lang == "py":
        simple = not re.match(r"(def|class|if|elif|else|for|while|try|except|finally|with|async|@|return\b|yield\b|raise\b|pass\b|\)|\]|\})", s) \
            and not re.search(r"[:(\[{,\\]\s*$", s) and not s.startswith(('"""', "'''"))
        nxt_indent = len(next_text) - len(next_text.lstrip()) if next_text and next_text.strip() else 0
        if simple and nxt_indent <= len(indent):
            yield "delete_statement", indent + "pass"
        if re.match(r"return\s+\S", s):
            yield "return_empty", indent + "return None"
        if re.match(r"raise\b", s):
            yield "delete_raise", indent + "pass"
    else:
        ends = s.endswith(";") or (lang == "go" and not re.search(r"[{(,\[]\s*$", s) and not s.startswith(("}", "func ", "type ", "var ", "const ", "case ", "default:")))
        if ends and not re.match(r"(return|break|continue|let |const |var |fn |pub |func |type |struct |impl |case |default)", s) \
                and not re.search(r"(:=|\bvar\b)", code):
            yield "delete_statement", indent + ("// mutant: deleted" if lang != "rs" else "// mutant: deleted")
        if re.match(r"return\s+[^;]+;?\s*$", s) and lang in ("js",):
            yield "return_empty", indent + "return undefined;"
        if re.match(r"(throw\b|panic\()", s):
            yield "delete_raise", indent + "// mutant: deleted throw"
    # comparisons
    for pat, rep in CMP:
        m = re.search(pat, code)
        if m and not re.search(r"=>|->|<-|::<|<\w+>", code[max(0, m.start() - 2): m.end() + 2]):
            yield "flip_comparison", text[: m.start()] + rep + text[m.end():]
            break
    # boolean operators / negation
    bool_ops = [(r"\band\b", "or"), (r"\bor\b", "and")] if lang == "py" else [(r"&&", "||"), (r"\|\|", "&&")]
    for pat, rep in bool_ops:
        m = re.search(pat, code)
        if m:
            yield "swap_and_or", text[: m.start()] + rep + text[m.end():]
            break
    if lang == "py":
        m = re.search(r"\bif not\s+", code)
        if m:
            yield "negate_condition", text[: m.start()] + "if " + text[m.end():]
        else:
            m = re.search(r"\b(if|elif|while)\s+(?!not\b)", code)
            if m and s.endswith(":"):
                yield "negate_condition", text[: m.end()] + "not (" + text[m.end(): text.rstrip().rfind(":")] + "):"
    else:
        m = re.search(r"\bif\s*\(?\s*!(?!=)", code)
        if m:
            i = code.index("!", m.start())
            yield "negate_condition", text[:i] + text[i + 1:]
    # literals
    lits = [(r"\bTrue\b", "False"), (r"\bFalse\b", "True")] if lang == "py" else [(r"\btrue\b", "false"), (r"\bfalse\b", "true")]
    for pat, rep in lits:
        m = re.search(pat, code)
        if m:
            yield "flip_boolean", text[: m.start()] + rep + text[m.end():]
            break
    m = re.search(r"(?<![\w.\[])(\d+)(?![\w.\]])", code)
    if m and not re.search(r"\[\s*$", code[: m.start()]):
        n = int(m.group(1))
        yield "perturb_int", text[: m.start()] + str(n + 1 if n != 1 else 0) + text[m.end():]
    m = re.search(r"([\"'])((?:\\.|(?!\1).){2,}?)\1", text)
    if m and not re.match(r"\s*(import|from|#|//)", text) and not re.search(r"(f|r|b)$", text[: m.start()]):
        yield "perturb_string", text[: m.start(2)] + "Xmut" + m.group(2) + text[m.end(2):]


def pick(cands, k, seed):
    """Round-robin across operators so each kind is represented, deterministic per feature."""
    rng = random.Random(seed)
    by = defaultdict(list)
    for c in cands:
        by[c["op"]].append(c)
    for v in by.values():
        rng.shuffle(v)
    order = ["delete_statement", "flip_comparison", "negate_condition", "return_empty", "delete_raise",
             "swap_and_or", "flip_boolean", "perturb_int", "perturb_string"]
    out = []
    while len(out) < k and any(by.values()):
        for op in order:
            if by[op] and len(out) < k:
                out.append(by[op].pop())
    return out


def process_task(tdir: Path, out: Path, k: int, log):
    url, sha = resolve_base(tdir)
    combined = None
    feats = sorted((p for p in tdir.glob("feature*") if (p / "feature.patch").exists()), key=lambda p: int(p.name[7:]))
    todo = [f for f in feats if not (out / tdir.parent.name / tdir.name / f.name / "summary.json").exists()]
    if not todo:
        return
    from check_gradeability_docker import image_for
    c = Container(image_for(tdir.parent.name, tdir.name))
    scratch = Path(tempfile.mkdtemp(prefix="mut_", dir=str(CACHE.parent)))
    try:
        for fdir in todo:
            label = f"{tdir.parent.name}/{tdir.name}/{fdir.name}"
            od = out / label
            od.mkdir(parents=True, exist_ok=True)
            gold = (fdir / "feature.patch").read_text(errors="replace")
            tests = (fdir / "tests.patch").read_text(errors="replace")
            t0 = time.time()
            base_res = c.grade(tests, gold)
            if not base_res["passed_grade"]:
                base_res = c.grade(tests, gold)  # one retry for flakiness
            tree = make_tree(url, sha, scratch / fdir.name, [filter_test_files(gold)])
            try:
                cands, infos = [], {}
                for path, ln, text in added_lines(filter_test_files(gold)):
                    p = tree / path
                    if not p.exists():
                        continue
                    src = p.read_text(errors="replace")
                    lines = src.split("\n")
                    if ln - 1 >= len(lines) or lines[ln - 1] != text:
                        continue  # patch/line mapping mismatch: skip rather than mutate the wrong line
                    lang = LANG[Path(path).suffix]
                    if path not in infos:
                        infos[path] = line_info(lang, src)
                    li = infos[path].get(ln, {"skip": False, "cont": False})
                    if li["skip"]:
                        continue
                    nxt = next((x for x in lines[ln:] if x.strip()), None)
                    for op, new in mutations(lang, text, nxt):
                        if li["cont"] and op in ("delete_statement", "return_empty", "delete_raise"):
                            continue
                        if new != text:
                            cands.append({"op": op, "path": path, "line": ln, "before": text, "after": new})
                chosen = pick(cands, k, label)
                rows = []
                for i, m in enumerate(chosen):
                    p = tree / m["path"]
                    orig = p.read_text(errors="replace")
                    lines = orig.split("\n")
                    lines[m["line"] - 1] = m["after"]
                    p.write_text("\n".join(lines))
                    patch = diff_vs_base(tree, lambda n: not is_test_path(n))
                    p.write_text(orig)
                    r = c.grade(tests, patch)
                    verdict = "survived" if r["passed_grade"] else (
                        "stillborn" if r["passed"] == 0 and STILLBORN.search(r["tail"]) else "killed")
                    rows.append(m | {"id": i, "verdict": verdict, "passed": r["passed"], "failed": r["failed"],
                                     "seconds": r["seconds"], "tail": r["tail"][-400:] if verdict != "killed" else ""})
            finally:
                remove_tree(bare_of(url), tree)
            with open(od / "mutants.jsonl", "w") as fh:
                for r in rows:
                    fh.write(json.dumps(r) + "\n")
            n = len(rows)
            kil = sum(r["verdict"] == "killed" for r in rows)
            sur = sum(r["verdict"] == "survived" for r in rows)
            stb = n - kil - sur
            summ = {"feature": label, "gold_passes": base_res["passed_grade"], "candidates": len(cands), "mutants": n,
                    "killed": kil, "survived": sur, "stillborn": stb,
                    "kill_rate": round(kil / (kil + sur), 3) if kil + sur else None,
                    "by_op": {op: {v: sum(r["op"] == op and r["verdict"] == v for r in rows) for v in ("killed", "survived", "stillborn")}
                              for op in sorted({r["op"] for r in rows})},
                    "seconds": round(time.time() - t0, 1)}
            (od / "summary.json").write_text(json.dumps(summ, indent=1))
            log(f"{label}: gold={'ok' if base_res['passed_grade'] else 'FAIL'} mutants={n} killed={kil} survived={sur} "
                f"stillborn={stb} rate={summ['kill_rate']} ({summ['seconds']}s)")
    finally:
        c.close()
        shutil.rmtree(scratch, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=Path("dataset"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--max-mutants", type=int, default=25)
    ap.add_argument("--only", nargs="*", help="repo_task/taskN")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    tasks = sorted(a.dataset.resolve().glob("*_task/task*"))
    if a.only:
        tasks = [t for t in tasks if f"{t.parent.name}/{t.name}" in a.only]
    log = lambda m: print(f"[{time.strftime('%H:%M:%S')}] {m}", file=sys.stderr, flush=True)
    log(f"{len(tasks)} tasks")
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(process_task, t, a.out.resolve(), a.max_mutants, log): t for t in tasks}
        for fu in as_completed(futs):
            try:
                fu.result()
            except Exception as e:  # keep going; the task is retried on the next run
                log(f"ERROR {futs[fu].parent.name}/{futs[fu].name}: {type(e).__name__}: {str(e)[:300]}")
    rows = [json.loads(p.read_text()) for p in sorted(a.out.glob("*_task/task*/feature*/summary.json"))]
    k, s, b = (sum(r[x] for r in rows) for x in ("killed", "survived", "stillborn"))
    log(f"done: {len(rows)} features, {k} killed / {s} survived / {b} stillborn, overall kill rate {k / max(k + s, 1):.3f}")


if __name__ == "__main__":
    main()
