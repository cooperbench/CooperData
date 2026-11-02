**Title**: Support dictionary-based relative time formats in Locales

The `past` and `future` attributes in `Locale` classes are currently limited to strings. This prevents locales from using different sentence structures based on the specific timeframe being humanized (e.g., "a day ago" vs "in the past hour").

`Locale.past` and `Locale.future` should now accept either a string or a mapping of timeframe keys to format strings. 

- When a mapping is provided, `describe()` should look for the specific `timeframe` key (e.g., "day", "minutes").
- If the specific timeframe is not present in the mapping, it should fall back to a `"default"` key.
- If neither the timeframe nor the `"default"` key exists in the mapping, a `ValueError` should be raised with the message `Relative format for <timeframe> or 'default' not found in <locale class name>` (e.g. `Relative format for hour or 'default' not found in CustomLocale`).
- Existing string-based `past` and `future` attributes should continue to work as before.

The `GreekLocale` should be updated to use this new capability. Its `past` format should change from `"{0} πριν"` to `"πριν από {0}"` (wrapped in a dictionary with a `"default"` key). Additionally, the month abbreviations in `GreekLocale` should be updated to include trailing periods (e.g., `"Ιαν"` becomes `"Ιαν."`).

```python
# Example of the new dictionary-based configuration in a Locale
class CustomLocale(Locale):
    past = {
        "day": "{0} ago",
        "default": "past {0}"
    }
```

**Files to modify**: arrow/locales.py