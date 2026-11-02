**Title**: Arrow.fromtimestamp() should support the fold parameter

`Arrow.fromtimestamp()` currently does not allow users to specify the `fold` attribute when creating an `Arrow` instance from a Unix timestamp. The `fold` attribute is necessary to disambiguate local times during a daylight saving time (DST) transition where the same wall clock time occurs twice.

`Arrow.fromtimestamp()` should accept an optional `fold` keyword argument (an integer). 

- If `fold` is provided, it must be either `0` or `1`. Any other value should raise a `ValueError` whose message is exactly `fold must be 0 or 1.` (including the trailing period).
- If `fold` is not provided, the resulting `Arrow` object should default to the `fold` value of the underlying `datetime` object (which is typically `0`).
- The provided `fold` value should be preserved in the returned `Arrow` instance.

```python
import arrow

# Should allow setting fold explicitly
a = arrow.Arrow.fromtimestamp(1699165800, fold=1)
assert a.fold == 1

# Should raise ValueError for invalid fold values
arrow.Arrow.fromtimestamp(1699165800, fold=2)  # Raises ValueError
```

**Files to modify**: arrow/arrow.py