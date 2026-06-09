Two files need changes:

- **`sqlparse/engine/grouping.py`** — in `group_functions`, after confirming the next token is a `Parenthesis`, peek two tokens ahead instead of immediately looking for `Over`. If the first peek is a keyword matching `IGNORE` or `RESPECT` and the second peek's value (uppercased) is `'NULLS'`, advance `eidx` to include both of those tokens. Only then check whether the token after that is an `Over` instance. The guard is important: `IGNORE`/`RESPECT` should only extend the group when immediately followed by `NULLS` — not otherwise.

- **`sqlparse/sql.py`** — in the `Function` class:
  - `get_parameters()` currently does `self.tokens[-1]` which breaks when `IGNORE NULLS` or `OVER` follows the parenthesis. Switch to `self.token_next_by(i=Parenthesis)` to locate the parenthesis by type rather than position; return an empty list if none is found.
  - Add a new public method `get_ignore_respect_nulls()` that scans `self.tokens` for a keyword token matching `IGNORE` or `RESPECT`, then checks whether the next non-whitespace token has value `'NULLS'` (case-insensitive). If so, return the two values joined in uppercase (e.g. `"IGNORE NULLS"`). Return `None` if no such pair is found.

Files: `sqlparse/engine/grouping.py`, `sqlparse/sql.py`
