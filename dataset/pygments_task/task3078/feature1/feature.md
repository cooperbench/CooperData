**Title**: HtmlFormatter should handle None values for HTML-escaped options

The `HtmlFormatter` currently uses the standard library `html.escape` to process several configuration options, such as `cssclass`, `cssstyles`, `filename`, `lineseparator`, `lineanchors`, and `linespans`. However, `html.escape` fails if it receives a `None` value because it attempts to call string methods on the input.

A new utility function `html_escape` should be implemented in `pygments.util` to provide a null-safe wrapper around `html.escape`. This utility should:
1. Return an empty string (`""`) if the input is `None`.
2. Otherwise, return the result of `html.escape(string, quote=quote)`.
3. Support the `quote` parameter (defaulting to `True`) to match the standard library's behavior.

The `HtmlFormatter` in `pygments/formatters/html.py` should be updated to use this new utility instead of `html.escape` for all relevant attributes. This ensures that passing `None` for these options does not crash the formatter and instead results in an empty string.

```python
# Desired behavior in HtmlFormatter
fmt = HtmlFormatter(cssclass=None, filename=None)
assert fmt.cssclass == ""
assert fmt.filename == ""
```

**Files to modify**: pygments/formatters/html.py, pygments/util.py