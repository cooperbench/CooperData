**Title**: Arrow.shift() should support optional imaginary time checking

The `shift()` method currently always checks if the resulting datetime is "imaginary" (for example, a time that falls within a Daylight Savings Time gap). If the time is imaginary, it is automatically resolved to a valid time using `dateutil`. This check can be computationally expensive and is not always desired.

`Arrow.shift()` should accept a new boolean parameter `check_imaginary`, defaulting to `True`. 

- When `True` (default), `shift()` continues to check if the resulting datetime exists and resolves it if it is imaginary. This preserves existing behavior.
- When `False`, `shift()` skips the existence check and resolution logic, returning the datetime as calculated by `relativedelta`.

Internal methods that rely on `shift()`, such as `range()`, `span()`, and `dehumanize()`, should explicitly pass `check_imaginary=True` to ensure their behavior remains consistent and robust against potential future changes to defaults.

```python
import arrow

# Current behavior (and default): 2:30 AM doesn't exist on DST transition
# It gets resolved to a valid time.
dt = arrow.get("2024-03-10 01:30:00", "US/Eastern")
shifted = dt.shift(hours=1) 

# New option to skip the check for performance or specific logic
fast_shifted = dt.shift(hours=1, check_imaginary=False)
```

**Files to modify**: arrow/arrow.py