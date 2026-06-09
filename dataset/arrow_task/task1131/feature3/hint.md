Add a `short_units: bool = True` parameter to `dehumanize()` in `Arrow`. The logic goes inside the existing loop over locale time units, right after `strings_to_search` is built: when `short_units` is True, look up the current `unit` in a map (`second`/`seconds` → `"s"`, `minute`/`minutes` → `"m"`, `hour`/`hours` → `"h"`, `day`/`days` → `"d"`, `week`/`weeks` → `"w"`, `month`/`months` → `"M"`, `year`/`years` → `"y"`) and inject an extra entry into `strings_to_search` with a key like `f"short_{unit}"` and value `f"{{0}}{abbrev}"`. The Mapping branch needs a `dict()` copy so it's mutable before you add to it.

Also fix the `ValueError` raised at the end: include the input string as `f"Input string {input_string!r} not valid. Note: Some locales do not support the week granularity in Arrow. ..."` — note the corrected spelling "granularity" (not "granulairty").

File: `arrow/arrow.py`
