Two small string fixes in `GreekLocale` inside `arrow/locales.py`. First, change the `past` class attribute from the suffix pattern `"{0} πριν"` to the prefix pattern `"πριν από {0}"`. Second, in the `month_abbreviations` list, fix the May entry at index 5 from `"Μαϊ"` to `"Μαΐ"` (note the diaeresis+accent on the ι). Both changes are in the same class, roughly lines 654–700.

File: `arrow/locales.py`
