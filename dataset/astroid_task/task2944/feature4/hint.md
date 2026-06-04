Two changes in `node_classes.py`, both aimed at the same combinatorial-explosion guard.

- On `JoinedStr`: add a class-level `max_inferred_combinations = 100` and a classmethod `is_too_many_combinations(count: int) -> bool` that returns `True` when `count > cls.max_inferred_combinations` (strictly greater than, so 100 is still allowed). In `_infer` on `JoinedStr`, maintain a `count` that increments for every item yielded by `_infer_from_values`; once `is_too_many_combinations(count)` is true, yield `util.Uninferable` (only if not already yielded) and `return`.
- On `FormattedValue._infer`: add a `count` variable; for each `value` from `self.value.infer(...)`, check `value is util.Uninferable` first and yield/skip it (guarded by `uninferable_already_generated`), then increment `count` and check `JoinedStr.is_too_many_combinations(count)` — if over the limit, yield `util.Uninferable` once and `return`. Also guard the existing `(ValueError, TypeError)` catch so it only yields `util.Uninferable` once.
- `Uninferable` must be yielded at most once across all failure paths in both methods.

Files: `astroid/nodes/node_classes.py`
