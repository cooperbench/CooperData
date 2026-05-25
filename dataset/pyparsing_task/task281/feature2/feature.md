**Title**: CloseMatch should support custom similarity functions

`CloseMatch` currently determines a match by counting character-by-character mismatches between the input and a target string. This approach is limited to simple Hamming-distance-style comparisons and cannot support more complex fuzzy matching logic like Levenshtein distance or Jaro-Winkler similarity.

`CloseMatch` should be updated to support custom similarity scoring. The constructor should accept two new optional parameters:
- `similarity_func`: A callable that accepts two strings (the candidate text and the target `match_string`) and returns a float similarity score.
- `min_similarity`: A float (defaulting to `0.7`) representing the threshold for a successful match.

When `similarity_func` is provided, the token should use it to evaluate the candidate string. If the returned score is greater than or equal to `min_similarity`, the match is successful. In this mode, the `mismatches` key in the resulting `ParseResults` should be an empty list, as specific mismatch indices are not relevant to the similarity score.

If `similarity_func` is not provided, `CloseMatch` should maintain its current behavior of using `max_mismatches` to validate the input.

```python
def simple_ratio(s1, s2):
    matches = sum(1 for a, b in zip(s1, s2) if a == b)
    return matches / len(s1)

# Matches if at least 80% of characters align
cm = CloseMatch("ATCATCGAATGGA", similarity_func=simple_ratio, min_similarity=0.8)
```

**Files to modify**: pyparsing/core.py