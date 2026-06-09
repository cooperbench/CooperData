All changes live in `astroid/brain/brain_random.py`. Rename `ACCEPTED_ITERABLES_FOR_SAMPLE` to `RANDOM_ITERABLES` and extract a shared `_validate_random_sequence(inferred_sequence, context)` helper that checks the node is one of those iterable types and that every element is inferable via `safe_infer`. Replace the old `_looks_like_random_sample` predicate with a general `_is_random_function(node, name)` helper and use it in the `register` function for all three transforms.

- Add `infer_random_shuffle`: accepts 1 or 2 args, infers the first arg, returns `iter([util.Uninferable])` (not `raise UseInferenceDefault`) if the sequence is not a `nodes.List` or fails `_validate_random_sequence`, otherwise returns `iter((nodes.Const(None),))`.
- Add `infer_random_randrange`: accepts 1–3 args, infers each arg and requires it to be a `nodes.Const` with an `int` value — return `iter([util.Uninferable])` for anything else; call `random.randrange(*values)` and return the result as a `nodes.Const`; catch `ValueError`, `TypeError`, and `IndexError` and return `iter([util.Uninferable])`.
- Update `infer_random_sample`: replace the old per-element-type check with `_validate_random_sequence`, and when that fails return `iter([util.Uninferable])` instead of raising `UseInferenceDefault`.
- Register all three inference functions in `register()` using `_is_random_function`.

File: `astroid/brain/brain_random.py`
