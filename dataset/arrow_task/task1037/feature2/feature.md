**Title**: Arrow.fromtimestamp() should support tz parameter as an alias for tzinfo

The `Arrow.fromtimestamp()` method currently accepts a `tzinfo` parameter to specify the timezone for the returned instance. To align with other factory methods and improve API flexibility, it should also accept a `tz` parameter.

The `tz` parameter should support the same inputs as `tzinfo` (e.g., a `tzinfo` object or a timezone string). If `tz` is provided, it should be used to determine the timezone of the resulting `Arrow` object.

If both `tzinfo` and `tz` are passed to the method, it should raise a `TypeError`.

```python
# New supported usage
arrow.Arrow.fromtimestamp(1600000000, tz="US/Pacific")

# Should raise TypeError
arrow.Arrow.fromtimestamp(1600000000, tzinfo="UTC", tz="US/Pacific")
```

**Files to modify**: arrow/arrow.py