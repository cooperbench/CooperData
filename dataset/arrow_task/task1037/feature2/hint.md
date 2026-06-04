Add a `tz` parameter to `Arrow.fromtimestamp()` in `arrow/arrow.py`. The signature should become `fromtimestamp(cls, timestamp, tzinfo=None, tz=None)`. Before the existing `tzinfo is None` guard, add two checks: if both `tzinfo` and `tz` are provided, raise `TypeError` with the message `"fromtimestamp() received both tzinfo and tz arguments"`; if only `tz` is provided (and `tzinfo` is `None`), assign `tzinfo = tz` so the rest of the method proceeds as normal. The `tz` parameter accepts the same types as `tzinfo` — a `tzinfo` object or a timezone string.

File: `arrow/arrow.py`
