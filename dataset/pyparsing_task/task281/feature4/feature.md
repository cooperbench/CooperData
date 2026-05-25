**Title**: CloseMatch should optionally include best match details in error messages

The `CloseMatch` token currently raises a generic `ParseException` when the input string contains more mismatches than allowed. It should be possible to see the actual candidate string and its similarity score in the error message to help debug grammar mismatches.

`CloseMatch` should accept a new keyword-only parameter `show_best`, defaulting to `False`.

When `show_best` is `True` and a match fails because the mismatch count exceeds `max_mismatches`, the `ParseException` message should be extended. The extended message should follow the format: `{original_msg}; best match {candidate!r} has score {score:.2f}`.

- The `candidate` is the substring of the input starting at the current parse location with the same length as the expected `match_string`.
- The `score` is calculated as `(len(match_string) - mismatches) / len(match_string)`. If `match_string` is empty, the score is `1.0`.
- To calculate the score correctly, the mismatch count must represent the total number of differing characters across the entire length of the `match_string`, rather than stopping as soon as the mismatch limit is exceeded.
- If the input string is too short to provide a candidate of the required length (i.e., the remaining input length is less than `len(match_string)`), the error message should remain the default one without the "best match" suffix.

```python
# Example behavior
cm = CloseMatch("APPLE", max_mismatches=1, show_best=True)

# Parsing "APXXX" would raise ParseException with message:
# "Expected 'APPLE' (with up to 1 mismatches); best match 'APXXX' has score 0.40"

# Parsing "APP" (too short) would raise ParseException with message:
# "Expected 'APPLE' (with up to 1 mismatches)"
```

**Files to modify**: pyparsing/core.py