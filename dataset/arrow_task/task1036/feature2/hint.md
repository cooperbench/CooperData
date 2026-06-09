Add `fold: Optional[int] = None` as a new keyword parameter to `Arrow.fromtimestamp()` in `arrow/arrow.py`. After the existing `dt = dt_datetime.fromtimestamp(timestamp, tzinfo)` call, add a validation block: if `fold` is not `None` and is not 0 or 1, raise `ValueError` with the message `"fold must be either 0 or 1"`; if `fold` is `None`, set it to `getattr(dt, "fold", 0)`. Then replace the hardcoded `fold=getattr(dt, "fold", 0)` in the `return cls(...)` call with just `fold=fold`.

File: `arrow/arrow.py`
