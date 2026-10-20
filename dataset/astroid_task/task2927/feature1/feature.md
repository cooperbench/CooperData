**Title**: Support equality and inequality constraints in inference

Astroid currently lacks a mechanism to narrow inferred values based on equality (`==`) and inequality (`!=`) comparisons. This means that in blocks guarded by checks like `if x == 1:` or `if x != None:`, the inference engine cannot filter out impossible values for `x`.

A new `EqualityConstraint` should be implemented to handle these cases. It should support:
- Comparison between constants (e.g., `x == 1`, `x != "string"`).
- Comparison between callables, such as classes, functions, and lambdas (e.g., `if func == my_function:`).

The constraint should recognize both `node == operand` and `operand == node` patterns (and their `!=` counterparts). When evaluating if a value is satisfied by the constraint:
- If the comparison involves constants, it should check for value equality.
- If the comparison involves callables, it should check for identity.
- If the inferred value or the operand is `Uninferable`, the constraint should be considered satisfied (no narrowing).
- If the operand does not resolve to a single definite value — either it cannot be inferred at all, or it has several possible inferred values (e.g. a parameter with a default, which may be either the default or an unknown argument) — the constraint should likewise be considered satisfied (no narrowing).
- For all other types of nodes where comparison logic isn't explicitly defined, it should default to being satisfied to avoid incorrect narrowing.

This constraint should be integrated into the existing constraint discovery logic so that it is automatically applied during inference in conditional branches.

**Files to modify**: astroid/constraint.py