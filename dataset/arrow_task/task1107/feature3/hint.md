Modify `dehumanize` in `arrow/arrow.py` to support fractional time values and multiple occurrences of the same unit in an input string. Add a `sum_units: bool = True` parameter to the signature.

Key changes:
- The `time_object_info` dict values should default to `0.0` (float) instead of `0`.
- The regex `num_pattern` and the `search_string` format placeholder must match floats like `1.5`, not just integers — use `r"\d+(?:\.\d+)?"`.
- Switch from `pattern.search()` to `pattern.finditer()` and loop over all matches, accumulating each `change_value` into `time_object_info` (add when `sum_units=True`, overwrite when `sum_units=False`).
- After processing all units, cascade fractional years into months (fractional part × 12) and fractional months into days (fractional part × 30.436875) before calling `shift`, since `relativedelta` doesn't accept floats.
- `sum_units=False` should use the **last** match for a unit (overwrite on each iteration), yielding the last parsed value.

Also add `AVG_DAYS_PER_MONTH = 30.436875` and `AVG_DAYS_PER_YEAR = 365.2425` to `arrow/constants.py` (inside the `except` block that already handles the 64-bit platform check).

Files: `arrow/arrow.py`, `arrow/constants.py`
