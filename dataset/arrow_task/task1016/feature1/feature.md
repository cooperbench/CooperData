**Title**: humanize() should raise ValueError for empty granularity list

The `humanize()` method on `Arrow` objects accepts a `granularity` parameter, which can be a single string or a list of strings representing timeframes.

Currently, providing an empty list as the `granularity` argument (e.g., `arw.humanize(other, granularity=[])`) does not handle the empty state gracefully. It should instead raise a `ValueError` with a clear message indicating that the list cannot be empty and must contain one or more valid timeframe units (such as 'second', 'minute', 'hour', 'day', 'week', 'month', 'quarter', or 'year').

```python
import arrow
arw = arrow.utcnow()

# Should raise ValueError:
arw.humanize(arw.shift(hours=1), granularity=[])
```

**Files to modify**: arrow/arrow.py