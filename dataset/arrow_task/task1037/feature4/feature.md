**Title**: Arrow.fromtimestamp() should support an explicit unit parameter

`Arrow.fromtimestamp()` currently relies on internal heuristics to guess whether a timestamp is in seconds, milliseconds, or microseconds based on its magnitude. This can lead to incorrect parsing for very small timestamps intended to be milliseconds/microseconds, or very large timestamps intended to be seconds, as the heuristic makes assumptions about the date range.

`Arrow.fromtimestamp()` should accept an optional `unit` parameter to explicitly define the scale of the input `timestamp`. 

Supported values for `unit` (case-insensitive):
- **Seconds**: `"s"` or `"seconds"`
- **Milliseconds**: `"ms"` or `"milliseconds"`
- **Microseconds**: `"us"` or `"microseconds"`

When `unit` is provided, the timestamp should be converted to seconds according to that specific unit, bypassing the automatic normalization logic. If `unit` is omitted or `None`, the existing heuristic-based normalization should be used to maintain backward compatibility.

If an unsupported string is passed to `unit`, a `ValueError` should be raised.

```python
# Currently, 1000 is treated as seconds (1970-01-01 00:16:40)
# With explicit units:
arrow.Arrow.fromtimestamp(1000, unit="ms")           # 1970-01-01 00:00:01
arrow.Arrow.fromtimestamp(1000, unit="microseconds") # 1970-01-01 00:00:00.001
```

**Files to modify**: arrow/arrow.py