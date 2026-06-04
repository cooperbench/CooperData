Modify `group_order` in `sqlparse/engine/grouping.py`. The function currently only scans for `T.Keyword.Order` tokens; extend the scan to also match `(T.Keyword, 'COLLATE')` by passing both matchers to `token_next_by`. Inside the loop, split on token type: the existing ASC/DESC logic stays unchanged, while a new `COLLATE` branch should also grab the *next* token (the collation name) and group `prev + COLLATE + next` into a single `sql.Identifier` — but only when there is a preceding `Identifier` or `Number` *and* a following token (no trailing COLLATE grouping). Add `@recurse()` so nested expressions like those inside parentheses are handled automatically.

Key behavioral requirements:
- `col COLLATE 'utf8_bin' ASC` must produce a single `Identifier` with value `"col COLLATE 'utf8_bin' ASC"` (COLLATE groups first, then ASC folds in).
- `col ASC COLLATE 'utf8_bin'` must similarly produce one `Identifier`.
- A bare `COLLATE` at the end with no following token must not be grouped.
- `COLLATE` with no preceding identifier/number must not be grouped.

File: `sqlparse/engine/grouping.py`
