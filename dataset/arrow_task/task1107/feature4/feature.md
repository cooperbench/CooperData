**Title**: Support precise month and year durations in dehumanize()

`Arrow.dehumanize()` currently uses calendar-based arithmetic when parsing relative time strings like "a month ago" or "2 years ago". This results in shifts of varying lengths depending on the starting date.

A new keyword argument `use_exact_provider: bool = False` should be added to `dehumanize()`. The option affects only `dehumanize()`; `humanize()` output is unchanged by it.

In `dehumanize()`, when `use_exact_provider` is `True`, the method should use fixed average durations for months and years instead of calendar-based shifting:
- **Month**: 30.436875 days
- **Year**: 365.2425 days (i.e. 12 × 30.436875)

Each parsed month and year is converted into its equivalent number of days, so the resulting time is shifted purely in days and no calendar month/year arithmetic takes place. With `use_exact_provider=False` (the default) the existing calendar-based behaviour is unchanged.

```python
arw = arrow.Arrow(2021, 1, 1, 12, 0, 0)

arw.dehumanize("a month ago")                           # <Arrow [2020-12-01T12:00:00+00:00]>
arw.dehumanize("a month ago", use_exact_provider=True)  # equal to arw.shift(days=-30.436875)
arw.dehumanize("a year ago", use_exact_provider=True)   # equal to arw.shift(days=-365.2425)
```
