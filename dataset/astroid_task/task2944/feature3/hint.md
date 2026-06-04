All changes live in the `JoinedStr` and `FormattedValue` classes in `astroid/nodes/node_classes.py`.

- Add `max_inferred_string_length = 1000` as a class attribute on `JoinedStr`, and a `@classmethod is_too_long(cls, string: str) -> bool` that returns `True` when `len(string) > cls.max_inferred_string_length` (strictly greater, so a string of exactly the limit passes).
- In `JoinedStr.infer()`, check the length before yielding a `Const` in both the single-component path and the multi-component accumulation path — yield `util.Uninferable` instead if `is_too_long` returns `True`.
- In `FormattedValue.infer()`, add an early check: if the inferred `value` is `util.Uninferable`, yield it immediately and `continue`. After formatting, if `is_too_long(formatted)` is `True`, yield `util.Uninferable` instead of the `Const`.
- The `is_too_long` classmethod must be defined before the docstring block that follows the class header (the patch shows it placed right after the new class attribute, before the existing docstring).

File: `astroid/nodes/node_classes.py`
