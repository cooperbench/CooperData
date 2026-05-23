**Title**: Support for decade and century time frames

Currently, `Arrow` objects support various time frames like `year`, `month`, `week`, `day`, etc., for rounding and range operations. However, larger units like `decade` and `century` are not supported.

`Arrow.floor()`, `Arrow.ceil()`, and `Arrow.span()` should accept `decade` (or `decades`) and `century` (or `centuries`) as valid frame arguments.
- A **decade** is defined as a 10-year period starting at the year ending in 0 and ending at the year ending in 9 (e.g., 2020–2029).
- A **century** is defined as a 100-year period starting at the year ending in 00 and ending at the year ending in 99 (e.g., 2000–2099).

`Arrow.range()` should also support these units to generate sequences of dates at 10-year or 100-year intervals.

```python
arw = arrow.get(2023, 5, 15)

# Floor/Ceil operations
arw.floor("decade")   # <Arrow [2020-01-01T00:00:00+00:00]>
arw.ceil("decade")    # <Arrow [2029-12-31T23:59:59.999999+00:00]>
arw.floor("century")  # <Arrow [2000-01-01T00:00:00+00:00]>

# Range operations
start = datetime(2000, 1, 1)
end = datetime(2030, 1, 1)
list(arrow.Arrow.range('decade', start, end)) 
# Returns arrows for 2000, 2010, 2020, 2030
```

When an unsupported frame is passed to these methods, the resulting `ValueError` message should include `decade(s)` and `century(s)` in the list of supported units.

**Files to modify**: arrow/arrow.py