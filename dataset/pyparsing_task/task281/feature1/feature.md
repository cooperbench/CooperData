**Title**: Add caseless parameter to CloseMatch class

The `CloseMatch` token currently only performs case-sensitive matching against its target string. This makes it difficult to use in contexts where minor typos and casing variations should both be tolerated.

`CloseMatch` should accept a new boolean parameter `caseless` in its constructor, defaulting to `False`. When set to `True`, the parser should ignore character casing when comparing the input text against the `match_string`. This means that characters differing only in case should not count toward the `max_mismatches` limit.

```python
# Currently, this fails to match "atcatcgaatgga" because it is case-sensitive
cm = CloseMatch("ATCATCGAATGGA", max_mismatches=2)

# Should match "atcatcgaatgga" with 0 mismatches
cm_caseless = CloseMatch("ATCATCGAATGGA", max_mismatches=2, caseless=True)

# Should match "xtcatcgaatggx" with 2 mismatches (the 'x' characters)
# while ignoring the casing of the other characters
```

The `caseless` setting should only affect the comparison logic used to identify matches and count mismatches; it should not alter the original `match_string` or the input text stored in the match results.

**Files to modify**: pyparsing/core.py