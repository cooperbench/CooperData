All changes live in `arrow/arrow.py`. There are three places to touch:

- Add `"decade"`, `"decades"`, `"century"`, `"centuries"` to the `_T_FRAMES` `Literal` type alias near the top of the file.
- In the `span()` helper (the internal method that builds floor/ceil), add a branch that maps `frame_absolute == "decade"` or `"century"` to `attr = "year"`, then after collecting the date values truncate the year: floor to the nearest 10 for decade (`year // 10 * 10`) and to the nearest 100 for century (`year // 100 * 100`). This sits right alongside the existing `quarter` → `month` branch and the existing week-alignment block.
- In the `_frame_to_unit()` helper (used by `range()`), add two `elif` branches — `["decade", "decades"]` returns `("decade", "years", 10)` and `["century", "centuries"]` returns `("century", "years", 100)` — mirroring the `quarter` branch above it. Also append `"decade(s)"` and `"century(s)"` to the `supported` list in the `else` clause so the `ValueError` message includes them.

The `ceil` boundary for a decade must be the last microsecond of year `floor_year + 9`, and for a century the last microsecond of year `floor_year + 99` — the existing span machinery handles this automatically once floor is computed correctly.

File: `arrow/arrow.py`
