**Title**: TzinfoParser should support (UTC prefix and trailing text in timezone strings

Currently, the `TzinfoParser` only recognizes strict offset strings that match the start and end of the input (e.g., `+01:00` or `-05:00`). It fails to parse timezone strings commonly found in email headers or system settings that include descriptive prefixes or suffixes.

The parser should be updated to handle strings that include an optional `(UTC` prefix and ignore any trailing text after the offset. For example, a string like `(UTC+01:00) Amsterdam, Berlin, Bern, Rom, Stockholm, Wien` should be successfully parsed as a UTC offset of +1 hour. 

The following behaviors should be supported:
- Optional `(UTC` prefix before the sign and digits.
- Recognition of the offset even if the string does not end immediately after the minutes (ignoring suffixes).
- Continued support for standard formats like `+HH:mm`, `-HH:mm`, and versions without colons.

```python
# Should now be supported:
TzinfoParser.parse("(UTC+01:00)")
TzinfoParser.parse("(UTC-01:00) Any trailing text")
TzinfoParser.parse("+01:00") # Existing behavior preserved
```

**Files to modify**: arrow/parser.py