All changes live in `arrow/arrow.py`. The work has four distinct parts:

- **Type literals & constants**: Add `"semester"` and `"semesters"` to `_T_FRAMES`, `"semester"` to `_GRANULARITY`, and mirror the existing quarter constants — `_MONTHS_PER_SEMESTER = 6` and `_SECS_PER_SEMESTER = 60 * 60 * 24 * 30.5 * 6` — then register `"semester"` in `_SECS_MAP`.
- **`shift()`**: Add `"semesters"` to the `additional_attrs` list and convert it to months (like quarters) by multiplying by `_MONTHS_PER_SEMESTER`. Also add `"semester"` to the `frame in ["month", "quarter", "year"]` day-clipping guard.
- **`span()`**: In `_get_frame_relative`, add a branch for `"semester"/"semesters"` returning `("semester", "months", 6)` and add `"semester(s)"` to the supported-frames list in the `ValueError`. In the span computation, treat `"semester"` like `"quarter"` for the `attr` assignment, and add a floor-shift branch: `floor = floor.shift(months=-((self.month - 1) % 6))`. The `ValueError` for an invalid frame must include `"semester(s)"` in the message. The error message for `week_start` out of range must read exactly `"week_start must be between 1 and 7."` (no "argument").
- **`floor()` / `ceil()`**: Change their signatures to `floor(self, frame, **kwargs)` and `ceil(self, frame, **kwargs)` and forward `**kwargs` to `self.span(frame, **kwargs)`.

File: `arrow/arrow.py`
