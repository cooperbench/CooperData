In `HtmlFormatter.__init__`, after `self.filename` is set via `html_escape`, also HTML-escape `self.title` in place (it's already populated from the base `Formatter` options, so read it back as `self.title = html_escape(self._decodeifneeded(self.title or ""))`).

Add a `_format_header` method that builds the combined header string: if `self.title` is set, wrap it in `<span class="title">...</span>`; if `self.filename` is set, wrap it in `<span class="filename">...</span>`; join the two parts with `": "` if both are present.

Then update the two places in `_wrap_lineanchors` / `_wrap_inlinelinenos` where the filename header is currently rendered:
- The `filename_tr` block (table linenos path): change the `if self.filename:` guard to `if self.filename or self.title:` and replace the hardcoded `<span class="filename">` with `self._format_header()`.
- The standalone `yield` before the `<pre>` (non-table linenos path): same guard change and same replacement.

The combined header when both are present must produce exactly `<span class="title">TITLE</span>: <span class="filename">FILENAME</span>` (colon-space separator). Title must be HTML-escaped (e.g. `<Script>` → `&lt;Script&gt;`). When only title is provided, no `<span class="filename">` should appear, and vice versa.

File: `pygments/formatters/html.py`
