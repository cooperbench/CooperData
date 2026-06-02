**Title**: Support for quarterly formatting and title-case modifiers

The formatting system currently lacks a way to represent quarters of the year and a way to transform token outputs to title case (capitalized).

A new formatting token `Q` should be supported, representing the quarter of the year (1 through 4). For example, January through March should return "1", April through June "2", and so on.

A new modifier prefix `!t` should be supported for any formatting token. When a token is prefixed with `!t`, the resulting string for that specific token should be capitalized (title-cased). This is particularly useful for locales where month names or meridians (am/pm) are lowercase by default.

A new global constant `FORMAT_QUARTERLY` should be added with the value `"YYYY-[Q]Q"`. This constant should be available both in the `arrow.formatter` module and exported at the package root in `arrow/__init__.py`.

```python
import arrow

# Quarterly token
arrow.get("2023-01-01").format("Q")  # "1"
arrow.get("2023-05-01").format("Q")  # "2"

# Quarterly constant
arrow.get("2023-05-01").format(arrow.FORMAT_QUARTERLY)  # "2023-Q2"

# Title-case modifier
# Assuming 'a' normally returns 'am'
arrow.get("2023-01-01 10:00:00").format("a")   # "am"
arrow.get("2023-01-01 10:00:00").format("!ta")  # "Am"
```

**Files to modify**: arrow/__init__.py, arrow/formatter.py