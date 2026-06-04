Add two new `Constraint` subclasses — `AttributeConstraint` and `CallableConstraint` — in `astroid/constraint.py`, following the same pattern as `TypeConstraint`. Also rename the `inferred` parameter to `value` in the `satisfied_by` signature of the base class and every existing subclass (`NoneConstraint`, `BooleanConstraint`, `TypeConstraint`).

Key requirements:
- `AttributeConstraint` matches `hasattr(node, "attr")` calls where the second argument is a string `Const`. Store the attribute name; `satisfied_by` calls `value.getattr(self.attr_name)` and catches `ResolveError` and `AttributeError` to determine presence. Import `ResolveError` from `astroid.exceptions`.
- `CallableConstraint` matches `callable(node)` calls (no keywords, exactly one arg). `satisfied_by` delegates to `value.callable()`.
- Both must handle `Uninferable` by returning `True`, and both must respect the `negate` flag via XOR (`self.negate ^ result`).
- `_match_constraint` needs a guard for `None` expr and a recursive unwrap for `UnaryOp` with `op == "not"` — flip `invert` and recurse into `expr.operand` — so that `if not hasattr(...)` / `if not callable(...)` work correctly.
- Register both new classes in `ALL_CONSTRAINT_CLASSES`.

File: `astroid/constraint.py`
