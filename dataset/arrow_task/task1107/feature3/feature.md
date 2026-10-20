**Title**: Support fractional values and repeated units in dehumanize()

`Arrow.dehumanize()` currently only recognises whole numbers in a relative time string, and it keeps a single value per time unit, so a string that mentions the same unit twice is only partly honoured.

`dehumanize()` gains a third keyword argument and becomes:

```python
Arrow.dehumanize(input_string: str, locale: str = "en_us", sum_units: bool = True) -> "Arrow"
```

1. **Fractional numbers** are accepted in the input string and shift by the fractional amount:

```python
arrow.get(2021, 1, 1, 12, 0).dehumanize("1.5 hours ago")  # <Arrow [2021-01-01T10:30:00+00:00]>
```

2. **Repeated units are summed** when `sum_units` is `True` (the default), so every occurrence of a unit contributes to the shift:

```python
arw = arrow.get(2021, 1, 1, 12, 0)
arw.dehumanize("2 hours and 1 hours ago")  # 3 hours back -> <Arrow [2021-01-01T09:00:00+00:00]>
```

3. When `sum_units=False`, the **last** occurrence of a unit in the string wins:

```python
arw.dehumanize("2 hours and 1 hours ago", sum_units=False)  # 1 hour back -> <Arrow [2021-01-01T11:00:00+00:00]>
```

4. A fractional number of **years** is expressed as whole years plus whole months (0.5 years = 6 months):

```python
arrow.get(2022, 1, 1).dehumanize("1.5 years ago")  # <Arrow [2020-07-01T00:00:00+00:00]>
```

Any leftover fractional month is converted to days using an average month length of 30.436875 days.

5. Strings mixing different units keep working unchanged:

```python
arrow.get(2021, 1, 3, 12, 0).dehumanize("2 days and 3 hours ago")  # <Arrow [2021-01-01T09:00:00+00:00]>
```

All other existing `dehumanize()` behaviour (locale validation, past/future sign detection, the "now" unit, and the existing `ValueError` messages for unsupported locales and invalid input strings) must be preserved.

**Files to modify**: arrow/arrow.py
