In `HtmlFormatter.__init__`, the `filename` option is currently html-escaped in a single line. Split that into a null-guard first (treat `None` as `''`), then escape, then read two new options: `filename_url` and `filename_id` (both default to `''`).

Add a `_format_filename()` helper method on `HtmlFormatter` that builds the `<span>` HTML:
- If `filename_url` is set, wrap the filename text in `<a href="...">` (html-escape the URL).
- If `filename_id` is set, add `id="..."` to the span's attributes (html-escape the ID).
- The attribute order must be `class="filename"` first, then `id="..."`.

Replace both existing hardcoded `<span class="filename">` constructions — one in the table-based line-number layout (`_wrap_tablelinenos`) and one in the div-based layout (`_wrap_div`) — with calls to `self._format_filename()`.

The exact expected output shapes are: `<span class="filename">text</span>`, `<span class="filename" id="ID">text</span>`, `<span class="filename"><a href="URL">text</a></span>`, and `<span class="filename" id="ID"><a href="URL">text</a></span>`.

File: `pygments/formatters/html.py`
