**Title**: Arrow.shift() should support the fold parameter for DST disambiguation

`Arrow.shift()` currently does not support the `fold` parameter, making it impossible to disambiguate wall clock times during Daylight Saving Time (DST) "fall back" transitions. In these transitions, the same wall clock time occurs twice; the `fold` attribute (0 or 1) is the standard Python mechanism to select which instance is intended.

`shift()` should be updated to accept a `fold` keyword argument (integer `0` or `1`, defaulting to `0`). This value should be applied to the resulting datetime object. When a shift results in a time that exists twice due to a DST transition, `fold=0` selects the first occurrence and `fold=1` selects the second. Any other `fold` value must raise `ValueError` with the message `fold must be either 0 or 1`.

Internal logic in `range()`, `span()`, and `dehumanize()` that utilizes `shift()` should be updated to explicitly specify `fold=0` in their internal calls. This ensures that interval calculations and human-readable time offsets remain predictable and deterministic when crossing DST boundaries.

```python
# Example: US/Eastern DST ends 2023-11-05 02:00:00. 01:00:00 occurs twice.
import arrow
dt = arrow.get("2023-11-05 00:00:00", "YYYY-MM-DD HH:mm:ss", tzinfo="US/Eastern")

# Default shift (fold=0) results in the first 01:00:00 (EDT, UTC-4)
# Output: 2023-11-05T01:00:00-04:00
print(dt.shift(hours=1).isoformat()) 

# Explicit fold=1 results in the second 01:00:00 (EST, UTC-5)
# Output: 2023-11-05T01:00:00-05:00
print(dt.shift(hours=1, fold=1).isoformat())
```

**Files to modify**: arrow/arrow.py