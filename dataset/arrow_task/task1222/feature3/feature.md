**Title**: Support for "semester" timeframe in Arrow

The `Arrow` class currently supports various timeframes like `year`, `quarter`, `month`, `week`, etc., for shifting, spanning, and ranging. It should be extended to support "semester" (6-month periods).

A semester is defined as a half-year block:
- Semester 1: January 1st to June 30th.
- Semester 2: July 1st to December 31th.

The following methods should be updated to support `semester` (singular) and `semesters` (plural):

- **`shift()`**: Should accept a `semesters` keyword argument. Shifting by 1 semester is equivalent to shifting by 6 months.
- **`span()`**: Should accept `"semester"` as a frame. The span of any date in the first half of the year should be Jan 1 to Jun 30; the second half should be Jul 1 to Dec 31.
- **`floor()` and `ceil()`**: Should accept `"semester"` as a frame. Additionally, these methods should be updated to accept and pass `**kwargs` to the underlying `span()` call. This allows users to pass parameters like `week_start` directly to `floor` and `ceil`.
- **`range()` / `span_range()`**: Should support `"semester"` and `"semesters"` as valid frames for generating sequences of dates.

When an unsupported frame is passed to these methods, the resulting `ValueError` message should include `semester(s)` in the list of supported frames.

While working on `span()`, its `week_start` validation message should also be shortened: when `week_start` is outside the range 1-7, the raised `ValueError` message must read exactly `week_start must be between 1 and 7.` (the word "argument" is dropped from the previous wording).

```python
import arrow

arw = arrow.get("2023-05-15")

# Shifting
arw.shift(semesters=1) # 2023-11-15
arw.shift(semesters=-2) # 2022-05-15

# Flooring and Ceiling
arw.floor("semester") # 2023-01-01T00:00:00
arw.ceil("semester")  # 2023-06-30T23:59:59.999999

# Spanning
arw.span("semester") # (<Arrow [2023-01-01T00:00:00]>, <Arrow [2023-06-30T23:59:59.999999]>)

# Range
start = arrow.get("2023-01-01")
end = arrow.get("2024-01-01")
list(arrow.Arrow.range("semester", start, end)) 
# [2023-01-01, 2023-07-01, 2024-01-01]

# Kwarg passing (new behavior for floor/ceil)
arw.floor("week", week_start=7) # Previously floor() did not accept week_start
```

**Files to modify**: arrow/arrow.py