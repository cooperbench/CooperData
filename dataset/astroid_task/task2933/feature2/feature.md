**Title**: Add inference support for random.choice and random.choices

Currently, `astroid` provides inference tips for `random.sample`, allowing the static analysis of code that picks multiple unique elements from a collection. However, `random.choice` and `random.choices` are not yet supported, leading to uninferable results when these functions are used in templates or analyzed by tools like Pylint.

The inference logic in `astroid/brain/brain_random.py` should be extended to support these two functions:

- `random.choice(seq)`: Should infer a single element from the provided sequence. The sequence must be a `List`, `Set`, or `Tuple`. If the sequence is empty or contains uninferable elements, the inference should fall back to the default.
- `random.choices(population, k=1)`: Should infer a `nodes.List` of `k` elements sampled from the population (with replacement). It should support the `k` keyword argument, defaulting to 1 if omitted.

Both functions should share the validation logic used by `random.sample`. Specifically, they should only attempt inference if:
1. The input sequence/population is a literal `List`, `Set`, or `Tuple`.
2. All elements within that collection are themselves inferable.
3. For `choices`, the `k` argument (if provided) is an integer.

If these conditions are not met, or if an exception (like `IndexError` on an empty sequence in `choice`) would occur, the agent should signal that inference is not possible.

```python
import random

# Should infer as one of the Const(int) nodes: 1, 2, or 3
val = random.choice([1, 2, 3])

# Should infer as a nodes.List containing two Const(str) nodes from the population
items = random.choices(["a", "b", "c"], k=2)
```

The existing implementation for `random.sample` should also be hardened to ensure it rejects sequences containing uninferable elements, matching the new behavior for `choice` and `choices`.

**Files to modify**: astroid/brain/brain_random.py