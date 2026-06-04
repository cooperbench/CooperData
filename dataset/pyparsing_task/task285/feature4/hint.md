Add a keyword-only `ignore` parameter to `delimitedList()` in `pyparsing/helpers.py`. The implementation needs a few coordinated pieces:

- Build the base expression `expr + ZeroOrMore(inner_delim + expr)` first, then call `.ignore(ignore)` on it before wrapping in `Combine` — not after.
- When `combine=True` and `ignore` is not `None`, pass `adjacent=False` to `Combine`; when `ignore` is `None`, use the default `Combine` (adjacent defaults to `True` — don't set it explicitly).
- Update `dlName` to append ` (ignore=<str(ignore)>)` when `ignore` is not `None`, so that `str(expr)` contains both `"ignore="` and the string representation of the ignore expression.
- Without `ignore`, default behavior must be fully preserved: `combine=True` without `ignore` still rejects whitespace/gaps between tokens.

File: `pyparsing/helpers.py`
