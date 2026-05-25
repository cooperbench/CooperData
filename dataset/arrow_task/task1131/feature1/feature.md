**Title**: Fix misspellings in Arrow.dehumanize docstring and error message

The `dehumanize` method in the `Arrow` class contains typographical errors that should be corrected to improve documentation and error reporting.

- In the `dehumanize` docstring, the word "attrbiutes" is currently used; this should be corrected to "attributes".
- The `ValueError` raised within `dehumanize` when an input string is invalid (specifically when it does not modify any time units) currently contains the typo "granulairty". This should be corrected to "granularity".

**Files to modify**: arrow/arrow.py