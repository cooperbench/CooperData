**Title**: Add depth parameter to humanize() to limit granularity units

The `humanize()` method currently allows specifying multiple units via a list in the `granularity` parameter, but it always returns all matching units. There is no way to limit the output to the top $N$ most significant units from that list.

`humanize()` should accept a new `depth` parameter (integer, optional). When `granularity` is a list, `depth` should limit the number of units included in the resulting string. For example, if `granularity=["year", "month", "day"]` and `depth=2`, the output should only include the year and month components, even if a day component is present.

- If `depth` is provided and is less than 1, a `ValueError` should be raised with the message: `"depth must be greater than or equal to 1."`.
- If `depth` is greater than the number of units available in the requested `granularity`, all available units should be returned (the current default behavior).
- When `depth` (or the data itself) results in only a single unit being displayed, the output should be formatted as a standard single-unit description (e.g., "a year ago") rather than using multi-unit formatting logic.
- The `only_distance` parameter should be respected regardless of the `depth` setting.
- Validation of the `granularity` list items should still occur even when `depth` is used to truncate the results.

```python
# Given a difference of 1 year, 2 months, and 3 days:
present = arrow.get(datetime(2023, 1, 1))
past = present.shift(years=-1, months=-2, days=-3)

present.humanize(past, granularity=["year", "month", "day"], depth=1)
# "a year ago"

present.humanize(past, granularity=["year", "month", "day"], depth=2)
# "a year and 2 months ago"

present.humanize(past, granularity=["year", "month"], depth=5)
# "a year and 2 months ago"
```

**Files to modify**: arrow/arrow.py