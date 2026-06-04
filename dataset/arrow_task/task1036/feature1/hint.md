In `Arrow.fromtimestamp`, the `None`-branch that sets up a default `tzinfo` currently uses `dateutil_tz.tzlocal()`. Change that one call to `dateutil_tz.tzutc()` so the method defaults to UTC instead of the local timezone. The docstring comment on the parameter should be updated to match. Explicitly passed tzinfo values (objects or strings) are unaffected.

File: `arrow/arrow.py`
