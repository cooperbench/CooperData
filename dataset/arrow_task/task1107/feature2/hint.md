Add a `round(frame)` method to the `Arrow` class in `arrow/arrow.py`, placed right after `ceil()` (around line 631). The implementation can lean on the existing `span(frame)` method: get the span's start and end, shift end by one microsecond to get the next boundary, then compare the distance from self to start vs. distance from self to next start — round down if closer to start, otherwise round up (ties go up).

Also update `dehumanize()` to accept an optional `rounding: Optional[_T_FRAMES] = None` keyword argument. After computing `current_time.shift(**time_changes)`, if `rounding` is not `None`, call `.round(rounding)` on the result before returning.

A small note on `constants.py`: a comment line was added inside an existing `except` block — that's a minor touch and shouldn't affect logic.

Key behavioral requirements:
- Exactly-halfway cases (e.g., 30 minutes into an hour) must round **up**, not down.
- `rounding=None` (the default) must preserve existing `dehumanize()` behavior with no rounding applied.
- `round()` returns a full `Arrow` instance (the span boundary), so sub-frame fields are zeroed out automatically via `span()`.

Files: `arrow/arrow.py`, `arrow/constants.py`
