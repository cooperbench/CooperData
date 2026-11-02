**Title**: Expand static inference for the random module

Currently, `astroid` only provides inference tips for `random.sample`. This support should be expanded to include other common methods from the `random` module: `choice`, `choices`, `shuffle`, and `randrange`. These tips should apply both to direct module calls (e.g., `random.choice()`) and to methods called on `random.Random` instances.

The inference logic should attempt to resolve the arguments to constant values or inferable sequences. If the inputs are valid, the agent should use the standard library `random` module to simulate the call and return the resulting inferred nodes.

**Supported Methods and Behavior:**
- `choice(seq)`: Should infer a single element from the sequence.
- `choices(population, k=1)`: Should infer a `List` containing `k` elements from the population.
- `sample(population, k)`: Should infer a `List` of `k` unique elements (existing behavior, but should be integrated into the new unified dispatch logic).
- `shuffle(x)`: Should infer `Const(None)`, mirroring the fact that `random.shuffle` modifies the list in place and returns `None`.
- `randrange(start, stop=None, step=1)`: Should infer a `Const` integer within the specified range.

**Constraints and Edge Cases:**
- **Input Types**: Sequences (`seq`, `population`, `x`) should be `List`, `Tuple`, or `Set` nodes. For `shuffle`, only `List` is supported.
- **Inferability**: All elements within a sequence must be inferable. If any element is `Uninferable`, the entire call should result in `Uninferable`.
- **Constants**: Arguments like `k`, `start`, `stop`, and `step` must be `Const` integers.
- **Error Handling**: If the `random` module would raise an exception (e.g., `random.sample` with a `k` larger than the population), the inference should return `Uninferable`.
- **Unsupported Arguments**: Whenever the arguments of one of these `random` methods do not meet the constraints above (unsupported sequence node type, non-integer constant, wrong number of arguments), the call should infer `Uninferable` instead of falling back to the default inference. For example, `random.shuffle((1, 2, 3))` infers `Uninferable` rather than the `None` of the standard library implementation. Calls whose callable does not resolve to the `random` module keep their default inference (e.g. `MyClass().sample([1, 2], 1)` still infers its own return value).
- **Node Metadata**: New nodes created during inference (like the `List` returned by `choices`) must preserve the `lineno`, `col_offset`, and `parent` information from the original call node.

```python
import random
# Inferred as a Const(value=1) or Const(value=2)
val = random.choice([1, 2])

# Inferred as a List of 3 Const nodes
vals = random.choices([10, 20], k=3)

# Inferred as a Const integer between 0 and 9
num = random.randrange(10)
```

**Files to modify**: astroid/brain/brain_random.py