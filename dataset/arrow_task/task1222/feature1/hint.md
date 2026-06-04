Two changes in `arrow/arrow.py`, both straightforward:

- Change `floor(self, frame)` and `ceil(self, frame)` to accept `**kwargs` and pass them through to `self.span(frame, **kwargs)`. The `week_start` kwarg is the main one.
- Move the `week_start` range-check in `span()` (currently at the top of the method, before `util.validate_bounds`) inside the `if frame_absolute == "week":` block so that out-of-range `week_start` values only raise `ValueError` when the frame is actually `"week"`. Passing `week_start=0` or `week_start=8` for non-week frames (hour, day, month, year) must silently succeed.

The error message must be exactly: `"week_start argument must be between 1 and 7."` (note the trailing period).

Files: `arrow/arrow.py`, `docs/guide.rst`
