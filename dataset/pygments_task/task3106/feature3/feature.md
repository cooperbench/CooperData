**Title**: HtmlFormatter should display the title option in the code block header

Currently, `HtmlFormatter` displays the `filename` option in a `<span class="filename">` header above the code block. While it also accepts a `title` option, that title is only used for the HTML document's `<title>` and `<h2>` tags when the `full` option is enabled.

`HtmlFormatter` should be updated to include the `title` in the code block header, matching the behavior of the `filename` option.

- The `title` should be HTML-escaped.
- If a `title` is provided, it should be wrapped in `<span class="title">...</span>`.
- If both `title` and `filename` are provided, they should be rendered together, separated by a colon and a space (`: `).
- This combined header should be rendered in all locations where the `filename` is currently displayed:
    - Inside the `<tr><th colspan="2" class="filename">` row when line numbers are rendered in a table.
    - As a standalone element preceding the code when line numbers are enabled but not in a table.
- If neither `title` nor `filename` is provided, no header row or span should be rendered.

```python
# Example behavior:
formatter = HtmlFormatter(title="My Script", filename="test.py")
# Header should contain:
# <span class="title">My Script</span>: <span class="filename">test.py</span>

formatter = HtmlFormatter(title="My Script")
# Header should contain:
# <span class="title">My Script</span>
```

**Files to modify**: pygments/formatters/html.py