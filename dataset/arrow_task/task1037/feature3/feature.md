**Title**: Arrow.fromtimestamp() should support an explicit fold parameter

`Arrow.fromtimestamp()` currently takes the `fold` value of the returned `Arrow` from the intermediate `datetime` it builds, so callers have no way to say which of two repeated wall times (for instance during a DST fall-back) they mean.

`Arrow.fromtimestamp()` should accept an optional `fold` parameter, after `tzinfo`, defaulting to `None`. When `fold` is `None` the current behavior is kept, so the returned object's `fold` is still derived from the converted timestamp. When `fold` is `0` or `1`, the returned `Arrow` must report exactly that value from its `fold` property.

If `fold` is given a value other than `0` or `1`, the method must raise `ValueError("fold must be 0 or 1.")`, with that exact message rather than the wording produced by the standard library's `datetime` constructor.

```python
arrow.Arrow.fromtimestamp(1600000000).fold           # 0
arrow.Arrow.fromtimestamp(1600000000, fold=1).fold   # 1
arrow.Arrow.fromtimestamp(1600000000, fold=0).fold   # 0
arrow.Arrow.fromtimestamp(1600000000, fold=2)        # ValueError: fold must be 0 or 1.
```

**Files to modify**: arrow/arrow.py
