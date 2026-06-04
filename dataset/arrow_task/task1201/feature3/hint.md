Two parts here. First, add `FORMAT_ISO8601_BASIC: Final[str] = "YYYYMMDDTHHmmssZ"` alongside the other format constants in `formatter.py`, then re-export it in `__init__.py` in both the import block and `__all__`.

Second, update `DateTimeFormatter._FORMAT_RE` in `formatter.py` to optionally capture a `![ul]` prefix before any token — the escaped-bracket group stays untouched so `[!uMMM]` is still treated as a literal. Then replace the one-liner `_FORMAT_RE.sub(...)` in `format()` with a small inner function: if the matched token starts with `!u` or `!l`, strip the two-character prefix, call `_format_token` on the remainder, then call `.upper()` or `.lower()` on the result. Numeric tokens like `YYYY` pass through unaffected because `.upper()`/`.lower()` on digit strings is a no-op.

Files: `arrow/formatter.py`, `arrow/__init__.py`
