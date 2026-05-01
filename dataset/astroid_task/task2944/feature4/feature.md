**Title**: Limit inferred combinations for f-strings (JoinedStr and FormattedValue)

Inference of f-strings (`JoinedStr` nodes) and their components (`FormattedValue` nodes) can currently lead to a combinatorial explosion if the interpolated variables have many possible inferred values. This can cause significant performance degradation or hangs during static analysis.

A limit should be introduced to cap the number of combinations explored during inference for these nodes.

- `JoinedStr` should have a class-level attribute `max_inferred_combinations` defaulting to `100`.
- `JoinedStr` should provide a class method `is_too_many_combinations(count)` to check if a given count exceeds this limit.
- During inference of a `JoinedStr`, the number of generated combinations should be tracked. If the number of combinations exceeds the limit, the inference should yield `util.Uninferable` and stop further processing for that node.
- `FormattedValue` inference should similarly respect this limit. Since a `FormattedValue` can have multiple inferred values for both its content and its format spec, the total number of resulting combinations should be capped using the `JoinedStr` limit.
- If a `FormattedValue` encounters an `Uninferable` value, an invalid format spec (resulting in `ValueError` or `TypeError` during formatting), or exceeds the combination limit, it should yield `util.Uninferable`. 
- Inference for these nodes should ensure that `util.Uninferable` is yielded at most once, even if multiple combinations fail or the limit is reached.

```python
# Example: limit = 2
# a = "1" or "2"
# b = "3" or "4"
# f"{a}{b}" 
# Inferred results should be: [Const("13"), Const("14"), Uninferable]
```

**Files to modify**: astroid/nodes/node_classes.py