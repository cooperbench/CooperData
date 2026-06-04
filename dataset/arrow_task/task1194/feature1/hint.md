Add a `check_imaginary: bool = True` keyword argument to the `shift()` method signature in `Arrow`. The existing imaginary-time resolution block (`if not dateutil_tz.datetime_exists(current)`) should only run when `check_imaginary` is `True`. Three internal call sites that call `shift()` — inside `range()`, `span()`, and `dehumanize()` — must be updated to explicitly pass `check_imaginary=True` so their behavior is pinned regardless of the default.

- `shift(hours=1)` with no flag should still resolve an imaginary time (hour ends up at 3 after a DST gap, not 2).
- `shift(hours=1, check_imaginary=False)` must skip resolution entirely and return the raw `relativedelta` result.

File: `arrow/arrow.py`
