**Title**: dehumanize() should support fractional values and new locales

`dehumanize()` currently only recognizes integer values in strings (e.g., "2 hours ago"). It should be updated to support fractional values using either a period or a comma as a decimal separator (e.g., "1.5 hours ago" or "1,5 hours ago").

A new parameter `normalize_fractions` (boolean, defaulting to `True`) should be added to `dehumanize()`.

When `normalize_fractions` is `True`:
- The parser should match floating point numbers in the input string.
- Fractional years should be decomposed into years and months (e.g., "1.5 years ago" results in a shift of 1 year and 6 months).
- Fractional months should be rounded to the nearest whole month.
- Other units (days, hours, minutes, seconds) should be processed as floats.

When `normalize_fractions` is `False`, the method should preserve its legacy behavior of only matching and parsing integers.

Additionally, the following locales should be added to the supported dehumanization list in the constants: `ko`, `ko-kr`, `he`, and `he-il`. Locales that remain outside that list (e.g. `hu`) must still cause `dehumanize()` to raise a `ValueError`.

```python
# Example behavior with normalize_fractions=True (default)
arw = arrow.get("2023-01-01 12:00:00")

# Fractional hours
arw.dehumanize("1.5 hours ago") 
# Result: 2023-01-01 10:30:00

# Fractional years decomposed to months
arw.dehumanize("1.5 years ago") 
# Result: 2021-07-01 12:00:00

# Comma support
arw.dehumanize("1,5 minutes ago")
# Result: 2023-01-01 11:58:30
```

**Files to modify**: arrow/arrow.py, arrow/constants.py