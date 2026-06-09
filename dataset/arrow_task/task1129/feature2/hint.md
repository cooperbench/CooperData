In `BengaliLocale._ordinal_number` in `arrow/locales.py`, the method falls off the end without returning anything when the input doesn't match any of the specific suffix conditions (e.g. negative numbers). Add a `return ''` as the fallback at the end of the method so it returns an empty string instead of `None` for unhandled values.

File: `arrow/locales.py`
