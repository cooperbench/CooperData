**Title**: arrow.get() and fromtimestamp() should support the fold parameter

The `fold` attribute (introduced in Python 3.6) is used to disambiguate local times during a repeated interval, such as a Daylight Saving Time (DST) transition where the clock is set back. While `Arrow` objects support `fold`, the primary entry points for creating them from timestamps do not currently allow setting it explicitly.

`arrow.get()`, `ArrowFactory.get()`, and `Arrow.fromtimestamp()` should accept an optional `fold` parameter (0 or 1). 

When a timestamp (integer, float, or numeric string) is passed to these methods:
- If `fold` is provided, the resulting `Arrow` object should use that value.
- If `fold` is not provided (is `None`), the resulting `Arrow` object should default to the `fold` value produced by the underlying `datetime.fromtimestamp` call (typically 0).

This allows users to correctly disambiguate wall clock times during DST "fall back" events when converting from Unix timestamps to local timezones.

```python
import arrow
from dateutil import tz

# 1699165800 is 2023-11-05 01:30:00 in US/Eastern
ts = 1699165800
tz_us = tz.gettz("US/Eastern")

# New behavior: explicitly set fold to disambiguate
a1 = arrow.get(ts, tzinfo=tz_us, fold=1)
assert a1.fold == 1

a0 = arrow.get(ts, tzinfo=tz_us, fold=0)
assert a0.fold == 0

# Also supported via fromtimestamp
a_ft = arrow.Arrow.fromtimestamp(ts, tzinfo=tz_us, fold=1)
```

**Files to modify**: arrow/api.py, arrow/arrow.py, arrow/factory.py