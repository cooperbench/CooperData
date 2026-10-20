**Title**: dehumanize() should support an explicit direction parameter

Currently, `dehumanize()` requires the input string to contain relative time indicators (such as "ago" or "in") to determine whether to shift the time into the past or future. If a string like "2 days" is provided without these indicators, the method raises a `ValueError`.

`dehumanize()` should accept a new `direction` keyword argument to handle cases where the direction is known but not present in the string.

- **Parameter**: `direction` (string), defaults to `"auto"`.
- **Allowed values**: `"auto"`, `"past"`, `"future"`. Any other value should raise `ValueError("direction must be 'auto', 'past' or 'future'")`.
- **Behavior**:
    - When `"auto"`, the existing behavior is preserved: the direction is parsed from the input string.
    - When `"past"`, the time shift is treated as negative (subtracted) if no direction is found in the string.
    - When `"future"`, the time shift is treated as positive (added) if no direction is found in the string.
    - If the input string contains its own direction indicators (e.g., "2 days ago"), these should take precedence over the `direction` parameter.
- **Error Handling**: The `ValueError` raised when the input string contains no recognisable time unit should include the invalid string in the message for better debugging: its message must start with `Input string '<the input string>' not valid.` (the string interpolated in single quotes, the rest of the existing message unchanged). The message of the `ValueError` reported for `"auto"` when the string carries no direction still contains `String does not contain any relative time information`.

```python
arw = arrow.get("2021-04-20 22:27:34")

# Currently raises ValueError; should now work
arw.dehumanize("2 days", direction="past") 
# <Arrow [2021-04-18T22:27:34+00:00]>

# String indicators take precedence
arw.dehumanize("2 days ago", direction="future")
# <Arrow [2021-04-18T22:27:34+00:00]>
```

**Files to modify**: arrow/arrow.py