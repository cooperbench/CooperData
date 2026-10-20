**Title**: delimitedList() should support an ignore parameter

`delimitedList()` currently provides a convenient way to define a list of expressions separated by a delimiter (defaulting to a comma). However, it lacks a built-in way to ignore specific patterns, such as comments, that may appear between the list elements and the delimiters.

`delimitedList()` should accept a keyword-only `ignore` parameter. If an expression is passed to `ignore`, the resulting list expression should skip any matches of that expression occurring between elements and delimiters.

When `combine=True` is specified:
- If `ignore` is provided, the internal `Combine` helper should be initialized with `adjacent=False`. This allows the ignored expressions and intervening whitespace to exist between the tokens being combined.
- If `ignore` is not provided, the legacy behavior of `Combine` (which defaults to `adjacent=True`) should be preserved.

The name of the returned expression (the value used in `setName()`) should be updated to include `(ignore=...)`, with `...` being the string representation of the `ignore` expression, when the parameter is provided. When `ignore` is not provided the name is unchanged from the current behavior.

```python
# Currently, this would fail to parse if comments are present
# expr = delimitedList(Word(alphas))
# expr.parseString("a, # comment\nb, c")

# New behavior with ignore
comment = pythonStyleComment
expr = delimitedList(Word(alphas), ignore=comment)
expr.parseString("a, # comment\nb, c") # -> ['a', 'b', 'c']

# With combine=True
# '1. # comment\n2. 3' -> '1.2.3'
expr_combined = delimitedList(Word(nums), delim=".", combine=True, ignore=comment)
```

**Files to modify**: pyparsing/helpers.py