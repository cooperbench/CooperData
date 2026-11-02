**Title**: Literal class should support case-insensitive matching

The `Literal` class is currently always case-sensitive. While `CaselessLiteral` exists in some contexts, the base `Literal` class lacks a built-in toggle to ignore case during matching.

`Literal` should accept a new boolean keyword argument `caseless`, defaulting to `False`. When `caseless=True`, the parser should match the input string regardless of case. 

The setting should also be readable from the expression as a public boolean attribute named `caseless` (mirroring `Keyword`), and it must survive copying (`copy.copy(expr)` / `expr.copy()`), so that a copy reports the same `caseless` value, keeps the same `match` string, and still parses caselessly.

When a match is found in caseless mode, the returned token should be the original string defined in the `Literal` constructor, not the specific casing found in the input text. This behavior should be consistent whether the match string is passed as a positional argument or via the `matchString` keyword argument.

```python
# Current behavior (and default)
lit = Literal("ABC")
lit.parse_string("abc")  # Raises ParseException

# New behavior
lit_caseless = Literal("ABC", caseless=True)
results = lit_caseless.parse_string("abc")
assert results[0] == "ABC"  # Returns defined string, not input string

lit_single = Literal("A", caseless=True)
assert lit_single.parse_string("a")[0] == "A"
```

The implementation should ensure that existing performance optimizations for single-character literals do not interfere with case-insensitive matching.

**Files to modify**: pyparsing/core.py