Two changes across two files:

- In `pygments/util.py`, add a top-level `html_escape(string, quote=True)` function that wraps `html.escape` but treats `None` as an empty string (returning `""`) instead of crashing. Import `html` inside the function.
- In `pygments/formatters/html.py`, replace the existing `import html` and all direct `html.escape(...)` calls with `html_escape(...)` from `pygments.util` (update the import line accordingly). Add a `show_filename` boolean option (default `False`) in `__init__`. In `_wrap_div` (or wherever the outer `<div>` tag is emitted), append `data-filename="{self.filename}"` only when both `self.show_filename` is `True` and `self.filename` is truthy.

Key behavioral requirements: when `show_filename=True` and `filename=None` (or empty), no `data-filename` attribute should appear. Filenames containing `"` must be escaped to `&quot;` in the attribute value. When string options like `cssclass` or `lineseparator` are passed as `None`, the formatter must not crash — `html_escape` should return `""` in that case, and a `<div>` with no `class` or `style` attributes should be emitted.

Files: `pygments/util.py`, `pygments/formatters/html.py`
