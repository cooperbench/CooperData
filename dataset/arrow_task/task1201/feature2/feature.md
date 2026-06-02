**Title**: Support for HTTP date formatting and ZZZZ token

Arrow currently lacks a built-in format for HTTP dates (RFC 7231), which requires UTC offsets to be represented specifically as "GMT". 

A new constant `FORMAT_HTTP` should be added and exported at the package level, defined as `"ddd, DD MMM YYYY HH:mm:ss ZZZZ"`. 

To support this, the formatter should recognize a new `ZZZZ` token. The behavior of `ZZZZ` should be:
- If the timezone offset is zero (UTC), it returns `"GMT"`.
- If the timezone offset is non-zero, it returns the numeric offset in `+HHMM` or `-HHMM` format (matching the existing `Z` token).

The internal token matching logic in the formatter should be updated to recognize this four-character `Z` sequence.

```python
import arrow

# UTC time
dt = arrow.get("2023-01-01T12:00:00Z")
dt.format(arrow.FORMAT_HTTP) 
# "Sun, 01 Jan 2023 12:00:00 GMT"

# Non-UTC time
dt_offset = arrow.get("2023-01-01T12:00:00+05:00")
dt_offset.format("ZZZZ")
# "+0500"
```

**Files to modify**: arrow/__init__.py, arrow/formatter.py