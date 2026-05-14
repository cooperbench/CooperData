**Title**: Enhanced inference for random.shuffle and random.randrange

The `random` module brain currently only supports basic inference for `random.sample`. Inference support should be extended to `random.shuffle` and `random.randrange`, and the existing `sample` inference should be made more robust.

### random.shuffle(x)
Inference for `shuffle` should return a `Const(None)` node, reflecting the function's in-place operation. 
- It should only trigger when the argument is a `list`. If the argument is an immutable sequence (like a `tuple` or `set`), it should return `Uninferable`.
- It should validate that all elements in the list are inferable. If any element is uninferable, the result of the call should be `Uninferable`.

### random.randrange(start, stop, step)
Inference for `randrange` should return a `Const` integer node.
- It should support 1, 2, or 3 arguments.
- All arguments must be integers (or nodes that infer to integer constants).
- If arguments are invalid (e.g., strings, missing, or out of range), it should return `Uninferable`.
- The returned value should be a valid result of `random.randrange` given the provided arguments.

### random.sample(population, k)
The existing inference for `sample` should be updated:
- It should share sequence validation logic with `shuffle`.
- If the population sequence contains uninferable elements, the filter should return `Uninferable` instead of falling back to default inference.
- It should continue to support `list`, `set`, and `tuple` as the population.

### General Requirements
- All three functions should be recognized whether called via the module (e.g., `random.shuffle(l)`) or imported directly (e.g., `from random import shuffle; shuffle(l)`).
- Inference should be registered via the `AstroidManager` using appropriate call transforms.

**Files to modify**: astroid/brain/brain_random.py