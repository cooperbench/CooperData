**Title**: arrow.get() should optionally return the original input alongside the parsed object

`arrow.get()` currently returns a single `Arrow` object. In some processing pipelines, it is useful to keep track of the raw input that produced a specific date-time object without wrapping the call in a custom helper.

`arrow.get()` (and the underlying `ArrowFactory.get()`) should accept a new keyword argument `return_original`, defaulting to `False`. When set to `True`, the return value should change from a single `Arrow` object to a tuple of `(Arrow, original_input)`.

The "original input" returned in the tuple should be determined as follows:
- If no positional arguments are provided (e.g., `arrow.get(return_original=True)`), the original input is `None`.
- If exactly one positional argument is provided, the original input is that specific argument.
- If two or more positional arguments are provided, the original input is a tuple containing all those positional arguments.

```python
# Current behavior (unchanged)
result = arrow.get("2023-01-01")
# result: <Arrow [2023-01-01T00:00:00+00:00]>

# New behavior
result, original = arrow.get("2023-01-01", return_original=True)
# result: <Arrow [2023-01-01T00:00:00+00:00]>, original: "2023-01-01"

result, original = arrow.get(2023, 1, 1, return_original=True)
# result: <Arrow [2023-01-01T00:00:00+00:00]>, original: (2023, 1, 1)

result, original = arrow.get(return_original=True)
# result: <Arrow [2023-10-27...]> (now), original: None
```

All type hints and overloads for `ArrowFactory.get` should be updated to reflect the new parameter and the conditional return type.

**Files to modify**: arrow/factory.py