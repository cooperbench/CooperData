**Title**: Literal should use __new__ as a factory for optimized subclasses

Currently, `Literal` performs performance optimization for single-character strings by manually overwriting its `__class__` attribute during initialization. This logic should be moved into `__new__` to allow `Literal` to act as a factory that returns the most appropriate subclass from the start.

- `Literal("")` currently raises a `ValueError`. It should instead return an instance of `Empty`.
- `Empty` should be changed from a direct `Token` subclass to a subclass of `Literal`.
- `Literal` instances created with a single character should return an optimized internal subclass for single-character matching.
- The `Literal` class should support both `match_string` and the legacy `matchString` keyword arguments.
- Copying a `Literal` (via `.copy()` or `copy.copy()`) must preserve all instance attributes and configuration, such as whitespace handling settings (e.g., `leave_whitespace()`), even when the factory logic is involved.

```python
# Current behavior: raises ValueError
# New behavior: returns an Empty() instance
e = Literal("")

# Current behavior: overwrites __class__ in __init__
# New behavior: __new__ returns the optimized subclass immediately
lit = Literal("a") 
```

**Files to modify**: src/pyparsing/core.py