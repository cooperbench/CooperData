Add two new inference functions in `brain_random.py` following the same pattern as `infer_random_sample`: `infer_random_uniform` and `infer_random_random`. Also replace the existing `_looks_like_random_sample` predicate with a generalized helper (e.g. `_is_random_func(node, func_name)`) that checks both `nodes.Attribute` and `nodes.Name` cases, then wire all three up in `register` using lambdas.

Key behavioral requirements:
- `infer_random_uniform` must return `util.Uninferable` if `len(node.args) != 2`, or if either argument does not infer to a `nodes.Const` whose `.value` is an `int` or `float`.
- `infer_random_random` must return `util.Uninferable` if `len(node.args) != 0`.
- Both successful paths should return a `nodes.Const` with the result of calling the real `random.uniform` / `random.random`, using `node.lineno`, `node.col_offset`, and `node.scope()` as positional/keyword args (mirror how `infer_random_sample` constructs its return node).
- You'll need to add `util` to the `from astroid import nodes, util` import line.

File: `astroid/brain/brain_random.py`
