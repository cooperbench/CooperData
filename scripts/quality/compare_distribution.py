"""Compare CooperData (train) vs CooperBench (test) task/feature distributions.

Usage:
    uv run --no-project --with scikit-learn --with pandas python scripts/quality/compare_distribution.py \
        --ours dataset --bench <CooperBench>/dataset --out <dir>

Every metric is computed with the same code on both sides so the numbers are
comparable (the paper's own Table 4 uses a slightly different function count).
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

LANG_BY_EXT = {
    ".py": "Python", ".pyi": "Python", ".go": "Go", ".rs": "Rust",
    ".js": "JS/TS", ".mjs": "JS/TS", ".cjs": "JS/TS", ".ts": "JS/TS", ".tsx": "JS/TS", ".jsx": "JS/TS",
}
NONCODE_RE = re.compile(r"(CHANGE|HISTORY|NEWS|README|\.md$|\.rst$|\.txt$|^docs?/|\.toml$|\.json$|\.lock$|\.cfg$|\.ya?ml$)", re.I)
TEST_DEF_RE = re.compile(
    r"^\+\s*(?:async\s+)?def\s+test\w*|^\+\s*func\s+Test\w*|^\+\s*#\[(?:tokio::)?test\]|^\+\s*(?:it|test)(?:\.each\([^)]*\))?\s*\(",
    re.M,
)
ASSERT_RE = re.compile(r"^\+.*\b(assert\w*|expect\(|pytest\.raises|assert_eq!|assert!|t\.(?:Error|Fatal)\w*|require\.\w+|\.should)", re.M)


def parse_patch(text: str):
    """Return list of (file, old_start, old_len, ctx) hunks plus +/- counts."""
    files, hunks, add, dele = set(), [], 0, 0
    cur = None
    for line in text.splitlines():
        if line.startswith("diff --git"):
            m = re.match(r"diff --git a/(\S+) b/(\S+)", line)
            cur = m.group(2) if m else None
            if cur:
                files.add(cur)
        elif line.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@\s?(.*)", line)
            if m and cur:
                hunks.append((cur, int(m.group(1)), int(m.group(2) or 1), m.group(3).strip()))
        elif line.startswith("+") and not line.startswith("+++"):
            add += 1
        elif line.startswith("-") and not line.startswith("---"):
            dele += 1
    return files, hunks, add, dele


def changed_ranges(text: str):
    """Old-side line ranges actually touched (- lines, or insertion points) per file."""
    out: dict[str, list[tuple[int, int]]] = {}
    cur, old = None, 0
    for line in text.splitlines():
        if line.startswith("diff --git"):
            m = re.match(r"diff --git a/(\S+) b/(\S+)", line)
            cur = m.group(1) if m else None
        elif line.startswith("@@"):
            m = re.match(r"@@ -(\d+)", line)
            old = int(m.group(1)) if m else 0
        elif cur is None or line.startswith(("---", "+++", "index ", "new file", "deleted file", "similarity", "rename")):
            continue
        elif line.startswith("-"):
            out.setdefault(cur, []).append((old, old))
            old += 1
        elif line.startswith("+"):
            out.setdefault(cur, []).append((old - 1, old))  # insertion between old-1 and old
        elif line.startswith(" ") or line == "":
            old += 1
    return out


def ranges_conflict(a, b, slack=1):
    """Proxy for git 3-way merge conflict: touched old-side lines within `slack` of each other."""
    for f in set(a) & set(b):
        for s1, e1 in a[f]:
            for s2, e2 in b[f]:
                if s1 <= e2 + slack and s2 <= e1 + slack:
                    return True
    return False


def lang_of(files):
    langs = [LANG_BY_EXT.get(Path(f).suffix) for f in files]
    langs = [l for l in langs if l]
    return max(set(langs), key=langs.count) if langs else "other"


def feature_row(src: str, repo: str, task: str, fdir: Path) -> dict:
    fp = (fdir / "feature.patch").read_text(errors="replace")
    tp = (fdir / "tests.patch").read_text(errors="replace") if (fdir / "tests.patch").exists() else ""
    md = (fdir / "feature.md").read_text(errors="replace")
    files, hunks, add, dele = parse_patch(fp)
    code_files = [f for f in files if not NONCODE_RE.search(f)]
    tfiles, thunks, tadd, tdel = parse_patch(tp)
    md_body = re.split(r"\*\*Files Modified\*\*", md)[0]
    return dict(
        src=src, repo=repo, task=f"{repo}/{task}", feature=fdir.name,
        lang=lang_of(files),
        feat_lines=add + dele, feat_add=add, feat_del=dele,
        feat_files=len(files), feat_code_files=len(code_files),
        feat_noncode_files=len(files) - len(code_files),
        feat_hunks=len(hunks),
        feat_funcs=len({(h[0], h[3]) for h in hunks if h[3]}) or (1 if hunks else 0),
        test_lines=tadd + tdel, test_add=tadd, test_files=len(tfiles),
        test_funcs=len(TEST_DEF_RE.findall(tp)),
        test_asserts=len(ASSERT_RE.findall(tp)),
        md_words=len(md_body.split()),
        md_backticks=md_body.count("`") // 2,
        md_codeblocks=md_body.count("```") // 2,
        md_has_files_section=int("**Files Modified**" in md),
        md_has_title=int(md.lstrip().startswith("**Title**")),
        has_hint=int((fdir / "hint.md").exists()),
        _md=md_body, _patch=fp,
    )


def load(root: Path, src: str):
    feats, tasks = [], []
    for repo_dir in sorted(p for p in root.iterdir() if p.is_dir() and p.name.endswith("_task")):
        for tdir in sorted(p for p in repo_dir.iterdir() if p.is_dir() and p.name.startswith("task")):
            fdirs = sorted((p for p in tdir.iterdir() if p.is_dir() and re.fullmatch(r"feature\d+", p.name) and (p / "feature.patch").exists()),
                           key=lambda p: int(p.name[7:]))
            rows = [feature_row(src, repo_dir.name, tdir.name, f) for f in fdirs]
            feats += rows
            rngs = [changed_ranges(r["_patch"]) for r in rows]
            pairs = list(itertools.combinations(range(len(rows)), 2))
            nconf = sum(ranges_conflict(rngs[i], rngs[j]) for i, j in pairs)
            comb = tdir / "combined.patch"
            cf, ch, ca, cd = parse_patch(comb.read_text(errors="replace")) if comb.exists() else (set(), [], 0, 0)
            tasks.append(dict(src=src, repo=repo_dir.name, task=f"{repo_dir.name}/{tdir.name}",
                              lang=rows[0]["lang"] if rows else "other",
                              n_features=len(rows), n_pairs=len(pairs), n_conflict_proxy=nconf,
                              combined_lines=ca + cd, combined_files=len(cf)))
    return pd.DataFrame(feats), pd.DataFrame(tasks)


def describe(df: pd.DataFrame, cols, by="src"):
    q = df.groupby(by)[cols].describe(percentiles=[.25, .5, .75]).T
    return q.unstack(level=1)


def auc_cv(X, y, model):
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.metrics import roc_auc_score
    p = cross_val_predict(model, X, y, cv=StratifiedKFold(5, shuffle=True, random_state=0), method="predict_proba")[:, 1]
    return roc_auc_score(y, p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours", type=Path, default=Path("dataset"))
    ap.add_argument("--bench", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    fo, to = load(a.ours, "CooperData")
    fb, tb = load(a.bench, "CooperBench")
    F, T = pd.concat([fo, fb], ignore_index=True), pd.concat([to, tb], ignore_index=True)
    F.drop(columns=["_md", "_patch"]).to_csv(a.out / "features.csv", index=False)
    T.to_csv(a.out / "tasks.csv", index=False)

    res: dict = {}
    # ---- sizes
    res["totals"] = {s: dict(repos=int(t.repo.nunique()), tasks=len(t), features=int(t.n_features.sum()),
                             pairs=int(t.n_pairs.sum()), conflict_rate_proxy=round(t.n_conflict_proxy.sum() / t.n_pairs.sum(), 3))
                     for s, t in T.groupby("src")}
    res["lang_features"] = F.groupby(["src", "lang"]).size().unstack(fill_value=0).to_dict(orient="index")
    res["lang_pairs"] = T.groupby(["src", "lang"]).n_pairs.sum().unstack(fill_value=0).to_dict(orient="index")
    # repo concentration: share of pairs from the largest repo
    for s, t in T.groupby("src"):
        rp = t.groupby("repo").n_pairs.sum().sort_values(ascending=False)
        res.setdefault("repo_concentration", {})[s] = dict(top_repo=rp.index[0], top_share=round(rp.iloc[0] / rp.sum(), 3),
                                                           top3_share=round(rp.iloc[:3].sum() / rp.sum(), 3))

    feat_cols = ["feat_lines", "feat_add", "feat_del", "feat_files", "feat_code_files", "feat_noncode_files", "feat_hunks",
                 "feat_funcs", "test_lines", "test_files", "test_funcs", "test_asserts", "md_words", "md_backticks", "md_codeblocks"]
    task_cols = ["n_features", "n_pairs", "combined_lines", "combined_files"]
    describe(F, feat_cols).to_csv(a.out / "feature_stats.csv")
    describe(T, task_cols).to_csv(a.out / "task_stats.csv")

    from scipy.stats import ks_2samp
    ks = {}
    for c in feat_cols:
        x, y = fo[c].values, fb[c].values
        r = ks_2samp(x, y)
        ks[c] = dict(ours_median=float(np.median(x)), bench_median=float(np.median(y)),
                     ours_mean=round(float(x.mean()), 1), bench_mean=round(float(y.mean()), 1),
                     ks=round(float(r.statistic), 3), p=float(f"{r.pvalue:.2g}"))
    for c in task_cols:
        x, y = to[c].values, tb[c].values
        r = ks_2samp(x, y)
        ks[c] = dict(ours_median=float(np.median(x)), bench_median=float(np.median(y)),
                     ours_mean=round(float(x.mean()), 1), bench_mean=round(float(y.mean()), 1),
                     ks=round(float(r.statistic), 3), p=float(f"{r.pvalue:.2g}"))
    res["ks"] = ks
    res["format"] = F.groupby("src")[["md_has_title", "md_has_files_section", "has_hint"]].mean().round(3).to_dict(orient="index")
    res["noncode_touch_rate"] = (F.assign(t=F.feat_noncode_files > 0).groupby("src").t.mean().round(3)).to_dict()

    # ---- two-sample classifier tests: how separable are the two sources?
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.feature_extraction.text import TfidfVectorizer
    y = (F.src == "CooperData").astype(int).values
    Xn = np.log1p(F[feat_cols].values.astype(float))
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))
    res["auc_numeric"] = round(auc_cv(Xn, y, lr), 3)
    tf = TfidfVectorizer(min_df=2, ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b[A-Za-z_][A-Za-z_]+\b")
    Xt = tf.fit_transform(F._md)
    lrt = LogisticRegression(max_iter=4000, C=1.0, class_weight="balanced")
    res["auc_text_featuremd"] = round(auc_cv(Xt, y, lrt), 3)
    lrt.fit(Xt, y)
    vocab = np.array(tf.get_feature_names_out())
    order = np.argsort(lrt.coef_[0])
    res["text_tokens_predict_cooperdata"] = vocab[order[-25:]][::-1].tolist()
    res["text_tokens_predict_cooperbench"] = vocab[order[:25]].tolist()

    # ---- leakage: nearest CooperBench neighbour for every CooperData feature (feature.md TF-IDF cosine)
    from sklearn.metrics.pairwise import cosine_similarity
    io, ib = np.where(y == 1)[0], np.where(y == 0)[0]
    S = cosine_similarity(Xt[io], Xt[ib])
    nn = S.argmax(1)
    leak = pd.DataFrame(dict(ours=F.task.values[io] + "/" + F.feature.values[io],
                             bench=F.task.values[ib][nn] + "/" + F.feature.values[ib][nn], cos=S.max(1).round(3)))
    leak.sort_values("cos", ascending=False).to_csv(a.out / "leakage_nn.csv", index=False)
    # baseline: within-CooperBench nearest neighbour across *different* tasks
    Sb = cosine_similarity(Xt[ib])
    tb_ids = np.asarray(F.task.values[ib], dtype=object)
    Sb[tb_ids[:, None] == tb_ids[None, :]] = 0
    res["leakage"] = dict(ours_to_bench_cos_p50=float(np.median(S.max(1)).round(3)), ours_to_bench_cos_max=float(S.max().round(3)),
                          bench_cross_task_cos_p50=float(np.median(Sb.max(1)).round(3)),
                          top5=leak.sort_values("cos", ascending=False).head(5).to_dict(orient="records"),
                          shared_repos=sorted(set(fo.repo.str.replace("_task", "")) & {r.split("_", 1)[-1].replace("_task", "") for r in fb.repo}))

    (a.out / "summary.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
