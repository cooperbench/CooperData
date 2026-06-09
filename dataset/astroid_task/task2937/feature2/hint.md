All changes go in `astroid/brain/brain_random.py`. You'll need to do four things:

- Add `nodes.Const` to `ACCEPTED_ITERABLES_FOR_SAMPLE` so string literals are accepted as populations.
- Add a helper `_get_elts(inferred_sequence)` that returns the element list for `List`/`Set`/`Tuple` nodes (via `.elts`) and for a string `Const` returns a list of per-character `nodes.Const` nodes; return `None` for anything else. Update `infer_random_sample` to call this helper instead of accessing `.elts` directly, and guard on `elts is None`.
- Add `infer_random_choice(node, context)` — expects exactly 1 argument, infers the sequence, calls `_get_elts`, raises `UseInferenceDefault` if `elts` is falsy or contains `UninferableBase`, then returns a single cloned element.
- Add `infer_random_choices(node, context)` — expects at least 1 argument, resolves `k` from the second positional arg or the `k` keyword (defaulting to 1), raises `UseInferenceDefault` if `k` is not an integer `Const`, then builds and returns a `nodes.List` with `k` sampled elements.
- Generalize `_looks_like_random_sample` into `_looks_like_random_func(node, func_name)` and register transforms for `"sample"`, `"choice"`, and `"choices"` using lambda predicates.

The `random.choices` k-fallback default of 1 (when no second arg and no `k` keyword is given) must be supported — `choices([1,2,3])` should infer a 1-element list. An invalid `k` (e.g. a string) or an empty sequence for `random.choice` must fall back to `UseInferenceDefault`.

File: `astroid/brain/brain_random.py`
