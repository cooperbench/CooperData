In `HtmlFormatter.__init__`, add a `self.cssid` attribute right alongside `self.cssclass` — read it from `options.get('cssid', '')`, decode it with `self._decodeifneeded`, and HTML-escape it with `html.escape`. Then in `wrap` (the method that emits the outer `<div>`), prepend `(self.cssid and f' id="{self.cssid}"')` before the existing `class` fragment so the attribute order is `id`, then `class`, then `style`. Empty/missing `cssid` must produce no `id=` attribute at all; double-quote characters in the value must be rendered as `&quot;` in the output.

File: `pygments/formatters/html.py`
