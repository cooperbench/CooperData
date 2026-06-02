**Title**: Support for case modifiers and ISO 8601 basic format

Arrow's `format()` method currently lacks a way to force specific casing (upper or lower) on localized or alphabetic tokens like month names (`MMM`) or day names (`dddd`). Additionally, there is no built-in constant for the ISO 8601 Basic format.

A new constant `FORMAT_ISO8601_BASIC` should be added to the `arrow` module and `arrow.formatter` with the pattern `"YYYYMMDDTHHmmssZ"`.

The formatter should be updated to support case modifiers that can be prefixed to any valid token:
- `!u` prefix: Forces the resulting token string to uppercase.
- `!l` prefix: Forces the resulting token string to lowercase.

For example, `!uMMM` should produce `JAN` and `!lMMMM` should produce `january`. If a token does not produce alphabetic characters (like `YYYY`), the modifier should have no effect on the output but the token should still be parsed and rendered correctly. Modifiers inside escaped blocks (e.g., `[!uMMM]`) should be treated as literal text.

```python
import arrow

a = arrow.get("2023-01-01")

# New constant
a.format(arrow.FORMAT_ISO8601_BASIC)  # "20230101T000000+0000"

# Case modifiers
a.format("!uMMM")   # "JAN"
a.format("!lMMMM")  # "january"
a.format("!uYYYY")  # "2023" (no change for numeric)
```

**Files to modify**: arrow/__init__.py, arrow/formatter.py