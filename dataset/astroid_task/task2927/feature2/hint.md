All changes go in `astroid/constraint.py`. Add two new constraint classes — `IdentityConstraint` and `IssubclassConstraint` — following the same pattern as the existing `TypeConstraint` (a `match` classmethod and a `satisfied_by` method). Then update `_match_constraint` and `_matches`.

Key points:

- `IdentityConstraint.match` handles `is` / `is not` compare nodes. The target node may appear on either the left or right side. When the operand is `None`, return `None` (defer to `NoneConstraint`). Negate logic: `is` with `negate=True` or `is not` with `negate=False` both mean the constraint is negated.
- `IssubclassConstraint.match` matches `issubclass(node, classinfo)` calls (two positional args, no keywords). `satisfied_by` should delegate to `helpers.class_or_tuple_to_container` + `helpers.object_issubclass` and catch `InferenceError`, `AstroidTypeError`, `MroError`, and `TypeError` — returning `True` on any of those.
- In `_matches`, add an identity check (`node1 is node2 → True`) after the existing structural checks so that the same node object always matches itself, even for node types with no structural rule.
- In `_match_constraint`, add two early-return branches before the loop over `ALL_CONSTRAINT_CLASSES`: a `not` unary op that recurses with `invert` flipped, and a `BoolOp` handler that recurses into each value for `and`-when-not-inverted or `or`-when-inverted, and returns early for the other combination.
- Register both new classes in `ALL_CONSTRAINT_CLASSES`.

File: `astroid/constraint.py`
