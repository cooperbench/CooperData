Update `delimitedList` in `pyparsing/helpers.py` to accept two keyword-only parameters `min` and `max` (use `*` in the signature to enforce keyword-only). Replace the existing single-line `Combine`/`ZeroOrMore` body with logic that:

- Validates early: raise `ValueError("min must be >= 0")` if `min < 0`, then raise `ValueError("max must be >= min")` if both are given and `max < min`. Default `min` to 1 after validation.
- Builds the repetition using the `(expr + (delim + expr) * (lo, hi))` range form — where `hi` is `max - 1` when `max` is set, else `None`. When `min == 0`, wrap in `Optional`; when `min == 0` and `max == 0`, return `Empty()`.
- For `combine=False`, suppress the delimiter (`Suppress(delim)`) in the inner repetition; for `combine=True`, keep it bare, then wrap the whole result in `Combine` as before.
- When `combine=True` and `min=0`, `parseString("")` must return `[""]` (an empty string token), not an empty list — this falls out naturally from wrapping an `Optional(...)` in `Combine`.

File: `pyparsing/helpers.py`
