Add a `caseless` keyword-only parameter (default `False`) to `CloseMatch.__init__` and store it as `self.caseless`. Then in `parseImpl`, right after unpacking each `(src, mat)` pair from the zip loop, lowercase both characters before comparing — but only when `self.caseless` is `True`. The original `match_string` and the returned match text must remain unchanged; only the comparison is case-folded. Case differences must not be counted as mismatches.

File: `pyparsing/core.py`
