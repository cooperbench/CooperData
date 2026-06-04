In `brain_random.py`, replace the single `infer_random_sample` / `_looks_like_random_sample` pair with a unified dispatch layer. Add a `RANDOM_METHODS` set covering `{"sample", "choice", "choices", "shuffle", "randrange"}`, update the predicate (`_looks_like_random_method`) to check against it, and write a top-level `infer_random_method` that resolves the method name from `node.func` (either `Attribute.attrname` or `Name.name`), verifies the inferred callable's `qname()` starts with `"random."`, then dispatches to per-method helpers.

Key behavioral requirements:
- `choice(seq)` — infer a single cloned element; sequence must be `List`, `Tuple`, or `Set`; any uninferable element yields `Uninferable`.
- `choices(population, k=1)` — infer a `nodes.List` of `k` cloned elements; `k` defaults to 1 if the keyword is absent; the new `List` node must carry the call's `lineno`, `col_offset`, and `parent=node.scope()`.
- `sample(population, k)` — same `List`-building pattern; `k > len(population)` must yield `Uninferable` (not raise).
- `shuffle(x)` — only accepts a `nodes.List` (not Tuple/Set); returns `nodes.Const(None)`.
- `randrange(start[, stop[, step]])` — all args must be `Const` integers (floats/strings → `Uninferable`); call `random.randrange(*args)` and return a `nodes.Const` of the result.
- Any call whose inferred callable does not have a `qname()` starting with `"random."` must fall through to `UseInferenceDefault` so other-class methods named `sample` etc. are not intercepted.
- All error/unresolvable paths return `iter([util.Uninferable])`, not `raise UseInferenceDefault`, inside the per-method helpers.

File: `astroid/brain/brain_random.py`
