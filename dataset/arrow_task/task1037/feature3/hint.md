Add an optional `fold` parameter to `Arrow.fromtimestamp`. Validate it at the top of the method — if provided and not in `(0, 1)`, raise `ValueError("fold must be 0 or 1.")` (exact string, with the period). Then, when constructing the final Arrow at the bottom of the method, pass `fold=fold if fold is not None else getattr(dt, "fold", 0)` instead of the existing `getattr(dt, "fold", 0)` default.

File: `arrow/arrow.py`
