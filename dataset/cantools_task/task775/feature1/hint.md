Two small changes in `monitor.py`, both straightforward. In `add_subparser`, add an optional `-f`/`--filter-regex` argument to `monitor_parser` (it is `None` when omitted). In `Monitor.__init__`, replace the hard-coded `self._filter = ''` with `self._filter = args.filter_regex or ''`, then, right before the curses setup block, call `self.compile_filter()` if `self._filter` is non-empty. That's it — the existing filter machinery handles everything else.

Note: keep `self._filter` a string even when `-f` is omitted. The interactive filter prompt (`f` key) calls `len(self._filter)` and slices it, so leaving it as `None` crashes the monitor as soon as the user opens the filter prompt.

File: `src/cantools/subparsers/monitor.py`
