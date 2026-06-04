Two typo fixes in `Arrow.dehumanize` in `arrow/arrow.py`: fix "attrbiutes" → "attributes" in the docstring, and fix "granulairty" → "granularity" in the `ValueError` message raised when the input string doesn't modify any time units. The exact corrected error message must read: `"Input string not valid. Note: Some locales do not support the week granularity in Arrow. If you are attempting to use the week granularity on an unsupported locale, this could be the cause of this error."`

Files: `arrow/arrow.py`, `CHANGELOG.rst`
