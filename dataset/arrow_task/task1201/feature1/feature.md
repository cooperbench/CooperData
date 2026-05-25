**Title**: Add FORMAT_RFC3339_STRICT for ISO 8601 compliant formatting

Currently, Arrow provides `FORMAT_RFC3339` which uses a space character to separate the date and time (e.g., `YYYY-MM-DD HH:mm:ssZZ`). While RFC 3339 allows a space for readability, the ISO 8601 specification and stricter implementations of RFC 3339 require a `T` separator.

A new constant `FORMAT_RFC3339_STRICT` should be added to provide this strict formatting. It should use the `T` separator between the date and time components. This constant should be defined in the formatter module and exported at the top-level `arrow` package alongside existing format constants.

```python
import arrow
dt = arrow.get("1975-12-25T14:15:16-05:00")

# Existing behavior:
# arrow.FORMAT_RFC3339 -> "1975-12-25 14:15:16-05:00"

# New behavior:
# arrow.FORMAT_RFC3339_STRICT -> "1975-12-25T14:15:16-05:00"
```

**Files to modify**: arrow/__init__.py, arrow/formatter.py