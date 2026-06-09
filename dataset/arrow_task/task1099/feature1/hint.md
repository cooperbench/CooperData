The fix is a one-line regex change in `TzinfoParser._TZINFO_RE` in `arrow/parser.py`. The current pattern anchors to start (`^`) and end (`$`) of the string and has no prefix handling. You need to:

- Add an optional non-capturing group for the `(UTC` prefix right after the start anchor: `(?:\(UTC)*`
- Drop the trailing `$` anchor so any suffix after the offset is silently ignored

The resulting pattern should still capture the same three groups (sign, hours, minutes) in the same positions so the rest of `parse()` needs no changes. Strings like `(UTC+01:00) Amsterdam, Berlin` and plain `+01:00` must both resolve to the correct `tzoffset`.

File: `arrow/parser.py`
