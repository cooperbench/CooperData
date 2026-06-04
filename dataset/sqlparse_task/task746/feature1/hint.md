The fix is a one-liner in `grouping.py`: add the `@recurse(sql.Identifier)` decorator directly above `group_order`. The `@recurse` decorator (already used on other grouping functions) makes the function walk into nested token lists before processing the top level, so `group_order` will correctly associate `DESC`/`ASC` keywords with their preceding identifier inside parentheses and other nested structures. After the change, parsing `(a desc)` should produce a `Parenthesis` whose inner token at index 1 is an `Identifier` with string value `'a desc'`.

File: `sqlparse/engine/grouping.py`
