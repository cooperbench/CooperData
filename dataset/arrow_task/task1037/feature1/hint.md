In `fromtimestamp`, the `tzinfo is None` branch currently assigns `dateutil_tz.tzutc()` — swap that to `dateutil_tz.tzlocal()`. The rest of the method (string parsing, explicit tzinfo passthrough) stays untouched. When called without a `tzinfo` argument, the result should compare equal to `datetime.now().replace(tzinfo=tz.tzlocal())`, not the UTC equivalent.

File: `arrow/arrow.py`
