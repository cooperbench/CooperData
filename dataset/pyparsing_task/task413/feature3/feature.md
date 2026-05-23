**Title**: Literal should support stripping whitespace from matched results

Currently, `Literal` matches a string exactly and returns the matched text as-is. In scenarios where `leave_whitespace()` is used, literals that include padding whitespace return that padding in the resulting tokens.

The `Literal` constructor should accept a new keyword-only argument `strip_whitespace` (defaulting to `False`). When `strip_whitespace=True`, the parser should still require an exact match of the literal string in the input, but the value returned in the results should be the stripped version of that string.

```python
# Match "  ABC  " but return "ABC"
lit = Literal("  ABC  ", strip_whitespace=True).leave_whitespace()

# This should succeed and return "ABC"
results = lit.parse_string("  ABC  ")
assert results[0] == "ABC"

# This should still fail because the input must match the literal exactly
# (including the spaces) even if they are stripped from the result.
lit.parse_string("ABC") # raises ParseException
```

This behavior should apply to standard literals as well as any internal optimizations used for single-character literals.

**Files to modify**: pyparsing/core.py