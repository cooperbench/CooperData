**Title**: delimitedList helper should support optional trailing delimiters

The `delimitedList` helper currently only matches lists that end with an expression. If a list ends with a trailing delimiter (e.g., `item1, item2,`), the parser fails to match the trailing character or stops before it, which is problematic for formats where trailing commas are optional or allowed.

`delimitedList` should accept a new keyword-only argument `allowTrailingDelim`, defaulting to `False`. When set to `True`, the helper should allow an optional delimiter at the end of the sequence.

The behavior of the trailing delimiter should respect the `combine` parameter:
- If `combine=False` (the default), any matched trailing delimiter should be suppressed from the returned list of tokens, matching the behavior of the internal delimiters.
- If `combine=True`, the trailing delimiter should be included in the resulting combined string if it is present in the input.

```python
from pyparsing import Word, alphas, hexnums, delimitedList

# Default behavior (allowTrailingDelim=False)
# This currently fails to consume the trailing comma:
# delimitedList(Word(alphas)).parseString("a, b, c,") 

# New behavior (allowTrailingDelim=True)
expr = delimitedList(Word(alphas), allowTrailingDelim=True)
expr.parseString("a, b, c,") # Should return ['a', 'b', 'c']

# With combine=True
expr_comb = delimitedList(Word(hexnums), delim=":", combine=True, allowTrailingDelim=True)
expr_comb.parseString("AA:BB:CC:") # Should return "AA:BB:CC:"
```

**Files to modify**: pyparsing/helpers.py