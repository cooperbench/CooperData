**Title**: Arrow.shift() should support disabling date normalization

Currently, `Arrow.shift()` automatically normalizes (clips) dates when a shift results in an invalid day. For instance, shifting January 31st forward by one month results in February 28th (or 29th). 

`Arrow.shift()` should accept a `normalize` boolean keyword argument, defaulting to `True`. When `True`, the existing clipping behavior is preserved. When `False`, if a shift involving `years`, `months`, or `quarters` results in a day that does not exist in the target month, a `ValueError` should be raised instead of clipping the date.

```python
# Current/Default behavior
arrow.get(2023, 1, 31).shift(months=1) 
# <Arrow [2023-02-28T00:00:00+00:00]>

# New behavior with normalize=False
arrow.get(2023, 1, 31).shift(months=1, normalize=False)
# Raises ValueError: Day 31 is out of range for month 2 in year 2023
```

The error message should clearly state the invalid day, month, and year. This validation should apply to any relative shift that moves the date into a month with fewer days than the current day. If the resulting day is valid in the target month (e.g., shifting January 15th to February 15th), no error should be raised.

**Files to modify**: arrow/arrow.py