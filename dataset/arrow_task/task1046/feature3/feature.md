**Title**: Enhanced pluralization support and Inuktitut locale implementation

The `Locale` base class currently assumes timeframe values are simple format strings. To support languages with complex pluralization rules (like dual forms) or dynamic formatting requirements, the `Locale` system should be extended.

The `timeframes` mapping in `Locale` subclasses should now support three types of values:
1.  **Strings**: The existing behavior (e.g., `"{0} hours"`).
2.  **Mappings**: A dictionary of plural forms. A new method `_get_plural_key(n)` should determine which key to use (e.g., `"one"`, `"two"`, `"other"`). The default implementation of `_get_plural_key` should return `"one"` if `n == 1` and `"other"` otherwise. If the key chosen for a given delta is not present in the mapping, the `"other"` entry should be used instead; if `"other"` is also absent, the formatted timeframe should be the empty string rather than an error.
3.  **Callables**: A function that accepts the integer delta and returns the formatted string.

Additionally, a `_post_process_humanized(humanized)` hook should be added to the `Locale` class. This method should be called at the end of `describe` and `describe_multi` to allow locales to perform final string transformations (such as custom casing or punctuation) on the generated output.

Using these new capabilities, the **Inuktitut** locale (`iu`, `iu-ca`) should be implemented. This locale requires a "dual" plural form (specifically for the number 2) in addition to singular and plural forms, so every timeframe except `now` is given as a mapping with `one`, `two` and `other` forms, and the `one` and `two` forms spell the numeral out literally instead of using a placeholder:
- Humanized timeframe templates for past and future: `{0} ᐊᓂᒍᖅᑎᓪᓗᒍ` and `{0} ᐊᓂᒍᖅᐸᑦ`.
- The conjunction word `ᐊᒻᒪ` for joining strings.
- Translations for relative time units, as `one` / `two` / `other`:
    - **now**: `ᒫᓐᓇ`
    - **second** and **seconds**: `1 ᓴᑲᓐ` / `2 ᓴᑲᓐ` / `{0} ᓴᑲᓐ`
    - **minute** and **minutes**: `1 ᒥᓂᑦ` / `2 ᒥᓂᑦ` / `{0} ᒥᓇᐃᑦ`
    - **hour** and **hours**: `1 ᐃᑲᕐᕋᖅ` / `2 ᐃᑲᕐᕌᒃ` / `{0} ᐃᑲᕐᕋᐃᑦ`
    - **day** and **days**: `1 ᐅᓪᓗᖅ` / `2 ᐅᓪᓗᒃ` / `{0} ᐅᓪᓗᐃᑦ`
    - **week** and **weeks**: `1 ᐱᓇᓱᐊᕈᓯᖅ` / `2 ᐱᓇᓱᐊᕈᓰᒃ` / `{0} ᐱᓇᓱᐊᕈᓰᑦ`
    - **month** and **months**: `1 ᑕᖅᑭᖅ` / `2 ᑕᖅᑭᒃ` / `{0} ᑕᖅᑭᑦ`
    - **year** and **years**: `1 ᐊᕐᕌᒍ` / `2 ᐊᕐᕌᒎᒃ` / `{0} ᐊᕐᕌᒍᐃᑦ`
- Month names and abbreviations (January through December), identical to each other: `ᔭᓐᓄᐊᕆ`, `ᕕᕝᕗᐊᕆ`, `ᒫᑦᓯ`, `ᐊᐃᑉᐳᕆ`, `ᒪᐃ`, `ᔫᓂ`, `ᔪᓚᐃ`, `ᐊᐅᒡᒍᔅᑎ`, `ᓯᑎᒻᐳᕆ`, `ᐅᒃᑐᒻᐳᕆ`, `ᓄᕕᒻᐳᕆ`, `ᑎᓯᒻᐳᕆ`.
- Day names and abbreviations (Monday through Sunday), identical to each other and left as the English `Monday`, `Tuesday`, `Wednesday`, `Thursday`, `Friday`, `Saturday`, `Sunday`.

Finally, `iu` and `iu-ca` should be added to the `DEHUMANIZE_LOCALES` set to support parsing humanized Inuktitut strings back into `arrow` objects.

```python
# Example of a custom locale using a callable timeframe
class DynamicLocale(EnglishLocale):
    timeframes = {
        "second": lambda n: "a moment" if n < 5 else f"{n} seconds",
        # ...
    }

# Example of a locale using the new plural keys
class DualPluralLocale(Locale):
    def _get_plural_key(self, n):
        if n == 1: return "one"
        if n == 2: return "two"
        return "other"
    
    timeframes = {
        "day": {"one": "1 day", "two": "2 days", "other": "{0} days"},
        # ...
    }
```

**Files to modify**: arrow/constants.py, arrow/locales.py