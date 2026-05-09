**Title**: JoinedStr and FormattedValue inference should have a string length limit

Inference of f-strings (`JoinedStr`) and their components (`FormattedValue`) currently has no upper bound on the length of the resulting string. This can lead to excessive memory usage or hangs when analyzing code that generates very large strings via f-string repetition or concatenation.

`JoinedStr` should gain a `max_inferred_string_length` class attribute, defaulting to 1000, and a class method `is_too_long(string)` to check a string against this limit.

The inference logic for both `FormattedValue` and `JoinedStr` should be updated to respect this limit:

- In `FormattedValue.infer()`, if the resulting formatted string exceeds the limit, it should yield `util.Uninferable`. Additionally, if the value being formatted is already `util.Uninferable`, it should yield `util.Uninferable` immediately.
- In `JoinedStr.infer()`, the final concatenated string should be checked against the limit. If it exceeds `max_inferred_string_length`, the inference should yield `util.Uninferable` instead of a `Const` node. This applies both to f-strings with a single component and those with multiple components.

```python
from astroid import nodes, extract_node

# Currently, this might infer a massive string
# With the change, if it exceeds JoinedStr.max_inferred_string_length:
node = extract_node('f"{"a" * 10000}"')
inferred = next(node.infer()) 
# inferred should be util.Uninferable
```

**Files to modify**: astroid/nodes/node_classes.py