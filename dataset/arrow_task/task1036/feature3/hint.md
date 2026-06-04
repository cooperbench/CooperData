Three coordinated changes across three files:

- `arrow/arrow.py`, `Arrow.fromtimestamp`: add a `fold: Optional[int] = None` parameter, change the default `tzinfo` from `dateutil_tz.tzlocal()` to `dateutil_tz.tzutc()`, and after computing `dt` resolve `fold` (defaulting to `getattr(dt, "fold", 0)` if `None` was passed) before forwarding it to the `cls(...)` constructor call that currently hardcodes `fold=getattr(dt, "fold", 0)`.
- `arrow/factory.py`, `ArrowFactory.get`: add `fold: Optional[int] = None` to all overload signatures and to the real implementation, pop it from `kwargs` alongside `normalize_whitespace`, validate that it is 0 or 1 (raise `ValueError` with a message matching `"fold must be"` if not), and pass `fold=fold` through to `self.type.fromtimestamp(arg, tzinfo=tz, fold=fold)` in the integer/float/string timestamp branch.
- `arrow/api.py`, the module-level `get` overloads: add `fold: Optional[int] = None` to each overload signature to keep the public API consistent.

The validation (`fold not in (0, 1, None)` → `ValueError`) belongs in `factory.py` before the dispatch logic, not inside `fromtimestamp`.

Files: `arrow/arrow.py`, `arrow/factory.py`, `arrow/api.py`
