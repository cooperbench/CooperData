**Title**: Membership constraints for "in" and "not in" comparisons

Astroid currently supports several constraints (None, Boolean, Type) to narrow inferred values within conditional blocks. However, it lacks support for membership checks using the `in` and `not in` operators. This means that in a block like `if x in [1, 2]:`, the inference engine does not use the list contents to validate potential values for `x`.

A new `MembershipConstraint` should be implemented to handle these cases. It should be capable of matching `nodes.Compare` expressions that use a single `in` or `not in` operation.

The constraint should determine if an inferred value satisfies the membership requirement:
- For `List`, `Tuple`, and `Set` containers, the inferred value should be compared against the inferred values of the container's elements.
- For `Dict` containers, the inferred value should be compared against the inferred values of the dictionary keys.
- If the operator is `not in`, the satisfaction logic should be inverted.
- If the container itself or any elements/keys within it are `Uninferable`, the constraint should return `True` (satisfied) to avoid incorrect narrowing.
- If the container infers to anything else (e.g. an integer, as in `container = 5; if x in container:`), the constraint should also return `True` (satisfied), so that no narrowing is performed.

This new constraint class must be registered with the existing constraint discovery logic so that it is utilized during inference.

**Files to modify**: astroid/constraint.py