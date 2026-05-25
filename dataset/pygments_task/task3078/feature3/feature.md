**Title**: HtmlFormatter should support a custom CSS ID for the wrapping div

`HtmlFormatter` currently allows users to customize the wrapping `<div>` using the `cssclass` and `cssstyles` options. However, there is no way to assign a specific `id` attribute to this element, which is often necessary for unique styling or anchor linking in generated HTML.

`HtmlFormatter` should accept a new option named `cssid`. When this option is provided, its value should be rendered as the `id` attribute of the wrapping `<div>`. 

- The `cssid` value must be HTML-escaped to ensure valid output.
- If `cssid` is not provided or is an empty string, no `id` attribute should be rendered on the `<div>`.
- The `id` attribute should appear alongside existing attributes like `class` and `style`.

```python
from pygments.formatters import HtmlFormatter

# Should produce <div id="code-123" class="highlight">...</div>
formatter = HtmlFormatter(cssid="code-123")

# Should handle characters requiring escaping
formatter = HtmlFormatter(cssid='id"with"quotes')
```

**Files to modify**: pygments/formatters/html.py