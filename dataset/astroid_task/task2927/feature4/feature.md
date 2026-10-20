**Title**: Support hasattr() and callable() in inference constraints

`astroid` uses a constraint system to narrow the inferred types of a variable within conditional blocks (e.g., `if x is None:` or `if isinstance(x, str):`). This system should be expanded to support `hasattr()` and `callable()` checks, allowing for more accurate type inference in "duck typing" or functional patterns.

Two new constraint types should be added:

- **AttributeConstraint**: This should match calls to `hasattr(obj, "attr")` where the first argument is the node being constrained and the second is a string constant. A value satisfies this constraint if it possesses the named attribute. The matched attribute name is exposed on the constraint as the public attribute `attr_name`, and the constructor accepts it as the second positional argument: `AttributeConstraint(node, attr_name, negate)`.
- **CallableConstraint**: This should match calls to `callable(obj)`. A value satisfies this constraint if it is determined to be callable.

The constraint matching logic should be updated to handle negation via the `not` operator. If a constraint is wrapped in `not`, its logic should be inverted (e.g., `if not callable(x):` should narrow `x` to non-callable types).

Additionally, the `satisfied_by` method signature in the `Constraint` base class and all its subclasses should be updated to use `value` as the parameter name for consistency. The internal registry of constraint classes must be updated to include these new implementations so they are checked during inference.

```python
def f(x):
    if hasattr(x, "execute"):
        # x should be constrained to types that have an "execute" attribute
        x.execute()
    
    if callable(x):
        # x should be constrained to callable types
        x()
```

**Files to modify**: astroid/constraint.py