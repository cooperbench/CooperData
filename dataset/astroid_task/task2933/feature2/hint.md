Extend `astroid/brain/brain_random.py` with three related changes:

- Rename `ACCEPTED_ITERABLES_FOR_SAMPLE` to `ACCEPTED_ITERABLES_FOR_RANDOM` and rename the `safe_infer` import alias to avoid a local name conflict (the patch imports it as `safe_infer_any`).
- Extract a shared helper `_check_sequence_and_elements(inferred_sequence, context)` that raises `UseInferenceDefault` if the sequence isn't a `List`/`Set`/`Tuple` or if any element is or infers to `UninferableBase`. Call this helper from `infer_random_sample` as well (hardening it against uninferable elements).
- Add `_infer_random_choice(node, context)`: accepts exactly 1 positional arg, calls `_check_sequence_and_elements`, raises `UseInferenceDefault` on an empty sequence, then returns a single cloned element (not a list).
- Add `_infer_random_choices(node, context)`: accepts ≥1 positional arg, reads the `k` keyword (default 1) and raises `UseInferenceDefault` if `k` is present but not an integer `Const`, then returns a `nodes.List` of exactly `k` cloned elements sampled from the population with replacement.
- Replace `_looks_like_random_sample` with a generic `_looks_like_random_func(node, name)` that checks `func.attrname`/`func.name`, and register all three inference tips in `register()` using lambdas.

Key behavioral requirements: `random.choice([])` must fall back to uninferable (not error); `random.choices([...], k="invalid")` must be uninferable; a sequence containing an uninferable variable must be uninferable for all three functions; `random.choices` returns a `nodes.List` whose `len(elts) == k`.

File: `astroid/brain/brain_random.py`
