Add a `fold: int = 0` parameter to `Arrow.shift()` in `arrow/arrow.py`. After computing the `relativedelta` shift, apply the fold value with `current.replace(fold=fold)` before the imaginary-time check. Validate the fold value and raise `ValueError` with the message `"fold must be either 0 or 1"` for any value other than 0 or 1. Additionally, update the three internal callers of `shift()` — inside `range()`, `span()`, and `dehumanize()` — to pass `fold=0` explicitly, keeping their behavior deterministic across DST boundaries.

File: `arrow/arrow.py`
