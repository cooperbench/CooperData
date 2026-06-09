Two changes to `arrow/locales.py`, both in the `Locale` base class and `SlovenianLocale`.

- Add `_get_plural_key(self, n: int) -> str` to `Locale`: return `"one"` if `n == 1`, `"other"` otherwise. Add `_post_process(self, humanized: str) -> str` to `Locale`: return the string unchanged. Both methods go at the top of the class body, before the docstring.
- Update `_format_timeframe` to handle three cases: if `timeframes[timeframe]` is a `dict`, call `_get_plural_key(abs_delta)` to pick the key, falling back to `"other"` if the key is missing; if it's callable, call it with `abs_delta`; otherwise keep the existing `.format(abs_delta)` path. The `_TimeFrameElements` union type also needs `Callable[[int], str]` added.
- Wrap the return value of `describe`, `describe_multi`, and `_format_relative` (including the `"now"` early-return path) with `self._post_process(...)`. Several locale subclasses (`EnglishLocale`, `GermanBaseLocale`, `HebrewLocale`, `ThaiLocale`, `LuxembourgishLocale`, `SinhalaLocale`) override these methods and return bare strings — each of those return sites also needs the `_post_process` wrapper.
- Replace `SlovenianLocale.timeframes` with per-key dicts (`"one"`, `"two"`, `"few"`, `"other"`) for all timeframes, and add `_get_plural_key` to `SlovenianLocale` using `n % 100`: 1 → `"one"`, 2 → `"two"`, 3–4 → `"few"`, else `"other"`.

File: `arrow/locales.py`
