Add a `direction: ClassVar[str] = "ltr"` attribute to the `Locale` base class in `arrow/locales.py`. Then, at the end of both `describe()` and `describe_multi()` — after all formatting is done but before the `return` — prepend the Unicode RLM character (`‏`) when `self.direction == "rtl"`. This must happen regardless of the `only_distance` flag.

Set `direction = "rtl"` on `ArabicLocale`, `FarsiLocale`, and `HebrewLocale`. Add a new `DivehiLocale` class at the bottom of `locales.py` with `names = ["dv", "dv-mv"]`, `direction = "rtl"`, the `past`/`future`/`and_word` strings, all 15 timeframe keys, and the month/day name lists (month_names and day_abbreviations both start with an empty string at index 0; day_names and day_abbreviations likewise start with `""`).

In `arrow/constants.py`, add `"dv"` and `"dv-mv"` to the `DEHUMANIZE_LOCALES` set.

Files: `arrow/locales.py`, `arrow/constants.py`
