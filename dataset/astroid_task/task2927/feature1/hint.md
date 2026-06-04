Add a new `EqualityConstraint` class to `astroid/constraint.py`, modeled after the existing constraint classes (e.g. `NoneConstraint`). It needs a `match` classmethod that accepts a `_NameNodes` node, a `nodes.Compare` expression, and a `negate` bool, returning a constraint instance when the expression is a single-op `==` or `!=` comparison involving `node` on either side — and flipping `negate` when the operator is `!=`. The `satisfied_by` method should:

- Return `True` immediately if `inferred` is `Uninferable`.
- Use `util.safe_infer` on `self.operand`; return `True` if the result is `Uninferable` or `None` (covers both unresolvable and ambiguous/multi-valued operands).
- For two `nodes.Const` nodes, compare by `.value`; for two callables (`.callable()` is truthy), compare by identity (`is`); for all other cases return `True`.
- Apply the `negate` flag with XOR: `self.negate ^ (equality_holds)`.

Finally, register `EqualityConstraint` in the `_CONSTRAINT_TYPES` tuple alongside `NoneConstraint`, `BooleanConstraint`, and `TypeConstraint`.

File: `astroid/constraint.py`
