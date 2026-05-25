**Title**: HtmlFormatter filename header enhancements: URL links and ID anchors

The `HtmlFormatter` currently allows specifying a `filename` option, which displays the filename in a `<span class="filename">` element above the code block. This functionality should be extended to support linking the filename to a external URL and providing a DOM ID for the container to allow for direct anchoring.

Two new options should be added to `HtmlFormatter`:
- `filename_url`: If provided, the filename text inside the span should be wrapped in an `<a href="...">` tag pointing to this URL. The URL itself should be HTML-escaped.
- `filename_id`: If provided, the `<span class="filename">` element should include this value as its `id` attribute. The ID should be HTML-escaped.

If both are provided, the span should receive the ID and contain the anchor tag.

```python
from pygments.formatters import HtmlFormatter

# New options usage
formatter = HtmlFormatter(
    filename="example.py",
    filename_url="https://github.com/example/repo/blob/main/example.py",
    filename_id="file-header-0"
)

# Expected HTML fragment:
# <span class="filename" id="file-header-0">
#   <a href="https://github.com/example/repo/blob/main/example.py">example.py</a>
# </span>
```

The formatter should also be made more robust regarding the `filename` input; if `filename` is explicitly passed as `None`, it should be treated as an empty string to avoid errors during HTML escaping or rendering. These changes should apply to all layouts where the filename is rendered, including both the table-based line number layout and the standard div-wrapped layout.

**Files to modify**: pygments/formatters/html.py