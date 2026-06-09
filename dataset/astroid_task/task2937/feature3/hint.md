Add `infer_random_randint` and `infer_random_randrange` inference functions in `brain_random.py`, modeled after the existing `infer_random_sample`. Both should use `safe_infer` on each argument, check that all inferred values are `nodes.Const` integers, then delegate to the real `random.randint` / `random.randrange` to get the result. Wrap the call in a `try/except (ValueError, TypeError)` and return `iter([util.Uninferable])` on failure (covers invalid ranges like `randint(10, 1)` or non-integer arguments). `randrange` must accept 1–3 arguments; anything outside that range should `raise UseInferenceDefault`.

Generalize `_looks_like_random_sample` into `_looks_like_random_func(node, func_name)` that takes the function name as a parameter and handles both `nodes.Attribute` (`.attrname`) and `nodes.Name` (`.name`) lookup. Register all three transforms in `register()` using lambdas: `lambda node: _looks_like_random_func(node, "randint")` etc.

Also move the `postinit_params` assignment inside the `if hasattr(node, "postinit") and _astroid_fields:` guard in `_clone_node_with_lineno`, and import `util` from `astroid`.

File: `astroid/brain/brain_random.py`
