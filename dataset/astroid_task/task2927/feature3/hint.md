Add a `MembershipConstraint` class to `astroid/constraint.py`, modeled after the existing `TypeConstraint`. You'll also need to add `bases` to the `from astroid import ...` line. The `match` classmethod should accept a `nodes.Compare` with exactly one op where that op is `"in"` or `"not in"` and the left-hand side matches the target node — take care with how `negate` combines with the op direction. Key behavioral requirements:

- For `List`, `Tuple`, and `Set` containers, compare the inferred value against each element's inferred value; return `True` (satisfied) if any element is `Uninferable`.
- For `Dict` containers, iterate over keys (the first item of each `(key, value)` pair); if a key is `None` (i.e. a `**kwargs` unpack), return `True`.
- For any other container type (e.g. an integer), return `True` — do not filter.
- If `util.safe_infer` on the container returns `Uninferable` or `None`, return `True`.
- Register `MembershipConstraint` in the `ALL_CONSTRAINT_CLASSES` frozenset at the bottom of the file alongside `NoneConstraint`, `BooleanConstraint`, and `TypeConstraint`.

File: `astroid/constraint.py`
