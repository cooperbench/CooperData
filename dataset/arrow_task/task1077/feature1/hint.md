Three coordinated changes are needed:

- **`arrow/constants.py`**: Add the Slavic locale strings (`be`, `be-by`, `pl`, `pl-pl`, `ru`, `ru-ru`, `bg`, `bg-bg`, `ua`, `uk`, `uk-ua`, `mk`, `mk-mk`) to the `DEHUMANIZE_LOCALES` list (the constant that gates which locales `dehumanize()` accepts). Insert them in the same block where `af` and `de` live.

- **`arrow/arrow.py`**: In `dehumanize()`, the regex compiled for each unit search string currently matches only `{search_string}` — change it to `(^|\b|\d){search_string}` so units are matched at the start of a string, at a word boundary, or immediately after a digit. This fixes false non-matches for Slavic multi-word humanized strings.

- **`arrow/locales.py`**: In `describe_multi()`, the final `_format_relative` call currently passes `timeframes[-1]` (the last unit). Replace it so it finds the first non-zero unit in the `timeframes` list, truncates its value, and passes that value along with any unit name (e.g., `"seconds"`) to `_format_relative`. Slavic locales pick different grammatical forms based on the numeric value, so using the last unit's value can produce the wrong relative string.

Files: `arrow/arrow.py`, `arrow/constants.py`, `arrow/locales.py`
