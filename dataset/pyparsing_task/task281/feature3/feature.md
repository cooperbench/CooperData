**Title**: CloseMatch should optionally include a similarity score

The `CloseMatch` token currently returns the `original` string and a list of `mismatches` in its `ParseResults`, but it does not provide a numerical measure of similarity.

`CloseMatch` should accept a new boolean keyword argument `include_score`, defaulting to `False`. When this is set to `True`, the resulting `ParseResults` should include a `score` key.

The score should be calculated as the ratio of matching characters to the total length of the expected `match_string`. Specifically:
- `score = (len(match_string) - len(mismatches)) / len(match_string)`
- If `match_string` is an empty string, the score should be `1.0`.

When `include_score` is `False` (the default), the `score` key should not be present in the results.

```python
# Example usage
cm = CloseMatch("ATCATCGAATGGA", max_mismatches=2, include_score=True)
res = cm.parse_string("ATCATCGXATGGA")
# res["score"] should be approximately 0.923 (12/13)
```

**Files to modify**: pyparsing/core.py