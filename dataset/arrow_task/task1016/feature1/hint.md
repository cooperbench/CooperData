In `humanize()`, the `else` branch (the list-granularity path) needs a guard at its top: before building `timeframes`, check whether `granularity` is falsy and raise `ValueError` if so. The exact error message must read: `"Empty granularity list provided. Please select one or more from 'second', 'minute', 'hour', 'day', 'week', 'month', 'quarter', 'year'."` — period included.

File: `arrow/arrow.py`
