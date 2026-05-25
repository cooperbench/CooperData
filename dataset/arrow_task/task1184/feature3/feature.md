**Title**: Compact humanization support for Locales

The `Locale` system should support a "compact" mode for humanizing time deltas, allowing for shorter output strings (e.g., "1λ" instead of "ένα λεπτό πριν" in Greek).

The `describe()` and `describe_multi()` methods in the `Locale` class should accept a new boolean parameter `compact`, defaulting to `False`. When `True`, the locale should use compact versions of timeframes and relative descriptors if they are defined.

To support this, the `Locale` base class should include the following class variables:
- `compact_past`: A format string for past deltas (e.g., `"{0}"`).
- `compact_future`: A format string for future deltas (e.g., `"in {0}"`).
- `compact_timeframes`: A mapping of timeframe keys (e.g., "minute", "hours") to their compact string representations.

If a locale does not provide compact definitions, it should fall back to the standard `past`, `future`, and `timeframes` values even when `compact=True` is requested.

Internal formatting methods `_format_timeframe` and `_format_relative` should be updated to accept the `compact` flag to facilitate this logic. Locales with custom implementations of these methods (such as `SinhalaLocale` or `AmharicLocale`) must also be updated to accept the new parameter.

The `GreekLocale` should be updated to implement these compact strings. Additionally, its `month_abbreviations` should be updated to include trailing periods (e.g., "Ιαν." instead of "Ιαν").

```python
# Example behavior with Greek locale
el = arrow.locales.get_locale("el")

# Standard
el.describe("minute", delta=-1) # "ένα λεπτό πριν"

# Compact
el.describe("minute", delta=-1, compact=True) # "1λ"
el.describe("hours", delta=-5, compact=True)  # "5ω"
```

**Files to modify**: arrow/locales.py