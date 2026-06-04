Two small changes in `monitor.py`, both straightforward. In `add_subparser`, add an optional `-f`/`--filter-regex` argument to `monitor_parser` (no default needed, it will be `None` when absent). In `Monitor.__init__`, replace the hard-coded `self._filter = ''` with `self._filter = args.filter_regex`, then, right before the curses setup block, call `self.compile_filter()` if `self._filter is not None`. That's it — the existing filter machinery handles everything else.

Note: the default value for `filter_regex` in the test harness's fake args dict is an empty string `''`, not `None`, so make sure the `None` guard only skips `compile_filter` when no argument was passed (the argparse default of `None`), not when an empty string is given.

File: `src/cantools/subparsers/monitor.py`
