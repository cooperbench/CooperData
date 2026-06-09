Add millennium/millennia as a first-class time frame throughout `arrow/arrow.py`, mirroring how `quarter`/`quarters` was added:

- Add `"millennium"` and `"millennia"` to the `_T_FRAMES` `Literal` type alias at the top of the file.
- Add a class constant `_YEARS_PER_MILLENNIUM: Final[int] = 1000` alongside `_MONTHS_PER_YEAR`, and add `"millennium": _SECS_PER_YEAR * 1000.0` to `_SECS_MAP`.
- In `span()`, add an `elif frame_absolute == "millennium": attr = "year"` branch (parallel to the `quarter` branch), and a floor-shift branch `floor = floor.shift(years=-((self.year - 0) % 1000))` for millennium alignment.
- In `_get_frames()`, add `elif name in ["millennium", "millennia"]: return "millennium", "years", 1000`, and include `"millennium(s)"` in the supported-frames error message string.
- In `shift()`, add `"millennia"` to `additional_attrs` and convert it to years the same way quarters are converted to months: `relative_kwargs["years"] += relative_kwargs.pop("millennia", 0) * self._YEARS_PER_MILLENNIUM`.
- Update `floor()` and `ceil()` signatures to accept `**kwargs: Any` and pass them through to `span()`.
- The `week_start` error message must read `"week_start must be in range [1, 7]."` (the old `"week_start argument must be between 1 and 7."` wording is being replaced).

Files: `arrow/arrow.py`
