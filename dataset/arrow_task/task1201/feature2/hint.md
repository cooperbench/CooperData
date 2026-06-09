Add `FORMAT_HTTP: Final[str] = "ddd, DD MMM YYYY HH:mm:ss ZZZZ"` to `formatter.py` alongside the existing format constants, then export it from `arrow/__init__.py` (both in the import block and in `__all__`).

To support the `ZZZZ` token in `DateTimeFormatter`:
- Extend the `_FORMAT_RE` regex to match four Z's: change `ZZ?Z?` to `ZZ?Z?Z?` so the pattern picks up `ZZZZ`.
- In `_format_token`, add `"ZZZZ"` to the existing `["ZZ", "Z"]` condition. Then, before computing the sign/hour/minute, add an early return of `"GMT"` when `token == "ZZZZ"` and `total_minutes == 0`. For non-zero offsets, `ZZZZ` should fall through and produce the same `+HHMM`/`-HHMM` output as `Z` (no colon separator).

`arrow.FORMAT_HTTP` must equal `"ddd, DD MMM YYYY HH:mm:ss ZZZZ"` and be present in `arrow.__all__`.

Files: `arrow/formatter.py`, `arrow/__init__.py`
