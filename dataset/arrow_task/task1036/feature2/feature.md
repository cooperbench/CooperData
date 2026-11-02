**Title**: Arrow.fromtimestamp() should support the fold parameter

`Arrow.fromtimestamp()` currently constructs an `Arrow` object from a timestamp and an optional timezone, but it does not allow the user to specify the `fold` attribute. The `fold` attribute is used to disambiguate wall times during daylight saving time transitions (e.g., when the clock "folds" back and the same local time occurs twice). Currently, `fromtimestamp()` always derives the fold value automatically from the underlying `datetime` object.

`Arrow.fromtimestamp()` should accept an optional `fold` keyword argument (an integer, either 0 or 1). 

- If `fold` is provided, the resulting `Arrow` object should use this value.
- If `fold` is `None` (the default), the method should continue its current behavior of extracting the `fold` value from the `datetime` object created during the conversion process (defaulting to 0 if the attribute is not present on the `datetime` object).
- If a value other than 0 or 1 is provided for `fold`, a `ValueError` whose message contains the text `fold must be either 0 or 1` should be raised (the same wording Python's `datetime` uses for an invalid fold).

```python
# Current behavior (fold is determined by the system/timezone)
a = arrow.Arrow.fromtimestamp(1699165800, tzinfo=tz_us)

# Desired behavior
a_0 = arrow.Arrow.fromtimestamp(1699165800, tzinfo=tz_us, fold=0)
a_1 = arrow.Arrow.fromtimestamp(1699165800, tzinfo=tz_us, fold=1)
```

**Files to modify**: arrow/arrow.py