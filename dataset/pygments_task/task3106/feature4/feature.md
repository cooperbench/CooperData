**Title**: Support displaying language name in HTML formatter

The `HtmlFormatter` currently supports displaying a filename via the `filename` option, but it cannot display the name of the language being highlighted. Users often want to show both the language and the filename as a header for the code block.

`HtmlFormatter` should accept two new options: `show_language` (boolean, defaults to `False`) and `language_name` (string, defaults to an empty string). 

When `show_language` is `True` and a `language_name` is provided, the formatter should include the language name in the output header, wrapped in a `<span class="language">...</span>` tag. If a `filename` is also provided, the two should be displayed together, separated by " - ". 

The header (containing the language, the filename, or both) should appear in both the standard `div` wrap and the table-based line number layout (`linenos='table'`). In the table layout, the header should be placed within the `<th>` element of the filename row.

The `language_name` must be HTML-escaped before being rendered. If `show_language` is `False`, the `language_name` should not be displayed even if provided.

```python
# Example usage:
formatter = HtmlFormatter(
    show_language=True, 
    language_name="Python", 
    filename="script.py"
)
# Expected header output:
# <span class="language">Python</span> - <span class="filename">script.py</span>
```

**Files to modify**: pygments/formatters/html.py