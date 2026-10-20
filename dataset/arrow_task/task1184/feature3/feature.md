**Title**: Compact humanization support for Locales

The `Locale` system should support a "compact" mode for humanizing time deltas, allowing for shorter output strings (e.g., "1λ" instead of "ένα λεπτό" in Greek).

The `describe()` and `describe_multi()` methods in the `Locale` class should accept a new boolean parameter `compact`, defaulting to `False`. When `True`, the locale should use compact versions of timeframes and relative descriptors if they are defined.

To support this, the `Locale` base class should include the following class variables:
- `compact_past`: A format string for past deltas (e.g., `"{0}"`).
- `compact_future`: A format string for future deltas (e.g., `"in {0}"`).
- `compact_timeframes`: A mapping of timeframe keys (e.g., "minute", "hours") to their compact string representations.

If a locale does not provide compact definitions, it should fall back to the standard `past`, `future`, and `timeframes` values even when `compact=True` is requested.

Internal formatting methods `_format_timeframe` and `_format_relative` should be updated to accept the `compact` flag to facilitate this logic. Locales with custom implementations of these methods (such as `SinhalaLocale` or `AmharicLocale`) must also be updated to accept the new parameter.

The `GreekLocale` should be updated to implement these compact strings. Concretely, its `compact_past` is `"{0}"` (the "πριν" wrapper is dropped) and its `compact_future` is `"σε {0}"`, and its `compact_timeframes` are: "now" → "τώρα", "second" → "1δ", "seconds" → "{0}δ", "minute" → "1λ", "minutes" → "{0}λ", "hour" → "1ω", "hours" → "{0}ω", "day" → "1ημ", "days" → "{0}ημ", "week" → "1εβδ", "weeks" → "{0}εβδ", "month" → "1μ", "months" → "{0}μ", "year" → "1έ", "years" → "{0}έ".

Additionally, its `month_abbreviations` should become exactly `["", "Ιαν.", "Φεβ.", "Μαρ.", "Απρ.", "Μαΐ.", "Ιουν.", "Ιουλ.", "Αυγ.", "Σεπτ.", "Οκτ.", "Νοεμ.", "Δεκ."]` — i.e. trailing periods are added, and the spellings of May, June, July, September and November are corrected to "Μαΐ.", "Ιουν.", "Ιουλ.", "Σεπτ." and "Νοεμ." respectively.

```python
# Example behavior with Greek locale
el = arrow.locales.get_locale("el")

# Standard
el.describe("minute", delta=-1, only_distance=True) # "ένα λεπτό"

# Compact
el.describe("minute", delta=-1, compact=True) # "1λ"
el.describe("minute", delta=1, compact=True)  # "σε 1λ"
el.describe("hours", delta=-5, compact=True)  # "5ω"
el.describe("day", delta=-1, compact=True)    # "1ημ"
el.describe_multi([("hours", -2), ("seconds", -11)], compact=True)  # "2ω και 11δ"
```

**Files to modify**: arrow/locales.py