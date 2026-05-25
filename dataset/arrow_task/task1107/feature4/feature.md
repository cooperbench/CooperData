**Title**: Support precise month and year durations in dehumanize() and humanize()

`Arrow.dehumanize()` currently uses calendar-based arithmetic when parsing relative time strings like "a month ago" or "2 years ago". This results in shifts of varying lengths depending on the starting date.

A new keyword argument `use_exact_provider: bool = False` should be added to both `humanize()` and `dehumanize()`. 

In `dehumanize()`, when `use_exact_provider` is `True`, the method should use fixed average durations for months and years instead of calendar-based shifting:
- **Month**: 30.436875 days
- **Year**: 365.24