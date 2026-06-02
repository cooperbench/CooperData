**Title**: HtmlFormatter should support including the filename in a data attribute

Currently, the `HtmlFormatter` accepts a `filename` option, but this filename is not included in the generated HTML output. Users often need to associate the highlighted code with its source filename in the DOM for client-side scripts or styling.

`HtmlFormatter` should support a new boolean option, `show_filename`, which defaults to `False`. When `show_filename` is `True` and a `filename` is provided to the formatter, the wrapping `<div>` element should include a `data-filename` attribute containing the filename.

The filename and other string-based options (such as `cssclass`, `cssstyles`, `lineseparator`, `lineanchors`, and `linespans`) should be consistently HTML-escaped. A utility function should be used to handle this escaping, ensuring that `None` values are treated as empty strings to avoid errors during formatting.

Example usage:
```python
from pygments.formatters import HtmlFormatter
from pygments import highlight
from pygments.lexers import PythonLexer

code = 'print("hello")'
formatter = HtmlFormatter(filename='test.py', show_filename=True)
result = highlight(code, PythonLexer(), formatter)
# The output div should look like:
# <div class="highlight" data-filename="test.py"><pre>...</div>
```

If `show_filename` is `True` but no `filename` is provided, or if `show_filename` is `False` (the default), the `data-filename` attribute should not be rendered in the HTML.

**Files to modify**: pygments/formatters/html.py, pygments/util.py