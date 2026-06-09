Add a `precise: bool = False` keyword argument to `Arrow.humanize()` in `arrow/arrow.py`. The change touches two spots inside the `else` branch of the granularity block: (1) in `gather_timeframes`, switch from true division to floor division when computing `value`, then add an early-return guard that skips appending and returns `_delta` unchanged only when `not precise and value == 0`; (2) fix the post-loop validation check — the old guard `len(timeframes) < len(granularity)` is wrong when `precise=True` produces zero-value frames, so replace it with a check that all requested granularity units are actually in the known `frames` list.

Key behavioral requirements:
- `precise=False` (default) must preserve existing behavior — zero-value units are still omitted.
- `precise=True` keeps every requested unit in output order, including those with value `0` (e.g. "an hour 0 minutes and 5 seconds ago").
- All-zero case with `precise=True` must work (e.g. "in 0 hours and 0 minutes"), not raise.
- Invalid granularity strings must still raise `ValueError` with message starting "Invalid level of granularity."

File: `arrow/arrow.py`
