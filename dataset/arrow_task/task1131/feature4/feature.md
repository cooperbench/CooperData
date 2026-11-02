**Title**: Add optional base parameter to Arrow.dehumanize()

Currently, `Arrow.dehumanize()` always calculates the relative time offset based on the instance it is called on (`self`). There is no way to provide a different reference point for the "humanized" string without calling the method on that specific instance.

`dehumanize()` should accept an optional `base` keyword argument:
- If `base` is `None` (default), the method should continue to use `self` as the reference point.
- If `base` is an `Arrow` instance, the relative time described in `input_string` should be applied to `base` instead of `self`.
- If `base` is provided but is not an `Arrow` instance, a `TypeError` should be raised with the message `f"base must be an Arrow object, not {type(base).__name__}"`.

The resulting `Arrow` object should inherit the timezone and properties of the reference point used.

Additionally, the `ValueError` raised when an input string fails to modify any units contains a typo ("granulairty"). This should be corrected to "granularity".

```python
arw = arrow.get("2021-04-20 22:27:34")
base = arrow.get("2021-05-20 22:27:34")

# Default behavior: relative to arw
arw.dehumanize("2 days ago") 
# <Arrow [2021-04-18T22:27:34+00:00]>

# New behavior: relative to base
arw.dehumanize("2 days ago", base=base)
# <Arrow [2021-05-18T22:27:34+00:00]>
```

**Files to modify**: arrow/arrow.py