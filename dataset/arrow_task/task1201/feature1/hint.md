Add `FORMAT_RFC3339_STRICT` right after `FORMAT_RFC3339` in `arrow/formatter.py` — same pattern as the existing constant but with a literal `T` between the date and time tokens instead of a space: `"YYYY-MM-DDTHH:mm:ssZZ"`. Then wire it up in `arrow/__init__.py` in two places: the `from arrow.formatter import ...` block and the `__all__` list, both adjacent to `FORMAT_RFC3339`.

Formatted output for `1975-12-25T14:15:16-05:00` must be `"1975-12-25T14:15:16-05:00"`.

Files: `arrow/formatter.py`, `arrow/__init__.py`
