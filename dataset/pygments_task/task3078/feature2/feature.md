**Title**: HtmlFormatter should support a wrap_styles option to normalize CSS strings

`HtmlFormatter` currently accepts `cssstyles` and `prestyles` options which are used as raw strings in the generated HTML (after escaping). There is no built-in way to ensure these strings are consistently formatted or terminated.

A new boolean option `wrap_styles` should be added to `HtmlFormatter`, defaulting to `False`. When set to `True`, any styles provided via `cssstyles` or `prestyles` should be normalized before being used in the output.

Normalization should perform the following steps:
1. Split the style string by semicolons.
2. Strip leading and trailing whitespace from each individual style declaration.
3. Remove empty declarations.
4. Re-join the declarations using `; ` (semicolon followed by a space).
5. Ensure the resulting string ends with a trailing semicolon if it is not empty.

Normalization happens while the options are being processed, so the normalized string is what the formatter exposes as its public `cssstyles` and `prestyles` attributes right after construction (and consequently what ends up in the generated HTML).

If `wrap_styles` is `False` (the default), the legacy behavior of using the strings as-is (except for standard HTML escaping) should be preserved.

```python
# Current behavior / wrap_styles=False:
# cssstyles="color: red;  padding: 5px " -> "color: red;  padding: 5px "

# New behavior with wrap_styles=True:
# cssstyles="color: red;  padding: 5px " -> "color: red; padding: 5px;"

assert HtmlFormatter(cssstyles="color: red;  padding: 5px ",
                     wrap_styles=True).cssstyles == "color: red; padding: 5px;"
assert HtmlFormatter(prestyles="margin: 0 ; ", wrap_styles=True).prestyles == "margin: 0;"
assert HtmlFormatter(cssstyles="", wrap_styles=True).cssstyles == ""
```

**Files to modify**: pygments/formatters/html.py