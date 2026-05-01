**Title**: FormattedValue inference should respect conversion flags

`FormattedValue` nodes (representing expressions inside f-strings) currently ignore the `conversion` attribute during inference. This leads to incorrect results when `!r` (repr), `!s` (str), or `!a` (ascii) flags are used within an f-string.

The inference logic for `FormattedValue` should be updated to respect these flags. Specifically:
- `!s` (integer value 115) should convert the value using `str()`.
- `!r` (integer value 114) should convert the value using `repr()`.
- `!a` (integer value 97) should convert the value using `ascii()`.

If the value to be formatted is `Uninferable`, the `FormattedValue` node should also infer as `Uninferable`. Otherwise, the conversion should be applied to the underlying value of the inferred result (e.g., the `.value` of a `Const` node) before any `format_spec` is processed.

A new public method `convert_value(value)` should be added to the `FormattedValue` class. This method should take a Python object and return it transformed according to the node's `conversion` flag.

```python
# Example behavior:
# f"{'hello'!r}" currently infers as Const("hello")
# It should infer as Const("'hello'")

# f"{'é'!a}" should infer as Const("'\\xe9'")
```

**Files to modify**: astroid/nodes/node_classes.py