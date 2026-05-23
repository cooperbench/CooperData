**Title**: Support dehumanize() for Slavic locales

The `dehumanize()` method currently lacks support for Slavic locales, which often feature complex pluralization and declension rules for relative time strings. 

The following changes should be implemented:

1.  **Locale Enablement**: Add support for the following Slavic locales and their regional variants: Belarusian (`be`, `be-by`), Polish (`pl`, `pl-pl`), Russian (`ru`, `ru-ru`), Bulgarian (`bg`, `bg-bg`), Ukrainian (`ua`, `uk`, `uk-ua`), and Macedonian (`mk`, `mk-mk`).

2.  **Improved Pattern Matching**: The internal regex logic in `dehumanize()` should be more robust when searching for timeframe units within an input string. It should correctly match units whether they appear at the start of a string, at a word boundary, or immediately following a digit.

3.  **Relative Formatting in Multi-unit Strings**: When humanizing multiple units (e.g., "2 hours and 5 minutes ago"), the `describe_multi()` logic should be updated to correctly determine the overall relative context. It should identify the first non-zero time unit in the sequence and use its value to select the appropriate relative formatting (past vs. future) from the locale. This ensures that locales with value-dependent relative strings (common in Slavic languages) use the correct grammatical form for the entire expression.

**Files to modify**: arrow/arrow.py, arrow/constants.py, arrow/locales.py