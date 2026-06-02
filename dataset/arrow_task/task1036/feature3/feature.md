**Title**: Arrow.fromtimestamp and arrow.get should support fold and default to UTC

The `Arrow.fromtimestamp` method currently defaults to the local timezone when no timezone is provided. To improve consistency with the rest of the library, it should default to UTC. 

Additionally, both `Arrow.fromtimestamp` and the primary entry point `arrow.get()` should support the `fold` parameter (introduced in PEP 495). This parameter is used to disambiguate wall times during daylight saving time transitions (0 for the first occurrence, 1 for the second).

Specific changes:
- `Arrow.fromtimestamp` should accept an optional `fold` parameter (0 or 1).
- `Arrow.fromtimestamp` should default its `tzinfo` to UTC instead of local time.
- `arrow.get()` (and the underlying `ArrowFactory.get`) should accept an optional `fold` parameter.
- When `arrow.get()` is used to create an object from a timestamp (integer, float, or string), it should pass the `fold` value through to the creation logic.
- If a `fold` value other than 0 or 1 is provided, it should raise a `ValueError`.

```python
# Current behavior: defaults to local, no fold support
# New behavior: defaults to UTC
arrow.Arrow.fromtimestamp(1699165800) 

# New behavior: support for fold to disambiguate DST
arrow.get(1699165800, tzinfo="US/Eastern", fold=1)
arrow.Arrow.fromtimestamp(1699165800, tzinfo="US/Eastern", fold=0)
```

**Files to modify**: arrow/api.py, arrow/arrow.py, arrow/factory.py