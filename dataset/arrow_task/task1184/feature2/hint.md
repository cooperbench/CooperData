In `Locale.describe()`, the line that selects `self.past` or `self.future` needs to handle the case where that attribute is a `Mapping` rather than a plain string. After selecting the direction, check `isinstance(relative_format, Mapping)`: if so, try `relative_format.get(timeframe)` first, then fall back to `relative_format.get("default")`; if both are `None`, raise `ValueError` with a message matching `"Relative format for {timeframe} or 'default' not found in {ClassName}"`. Also update the type annotations for `past` and `future` on `Locale` from `ClassVar[str]` to `ClassVar[Union[str, Mapping[TimeFrameLiteral, str]]]`.

For `GreekLocale`: change `past` from the plain string `"{0} πριν"` to `{"default": "πριν από {0}"}` (and wrap `future` similarly as `{"default": "σε {0}"}`), and add a trailing period to every entry in `month_abbreviations` (e.g. `"Ιαν"` → `"Ιαν."`).

File: `arrow/locales.py`
