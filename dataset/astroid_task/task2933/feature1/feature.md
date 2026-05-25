**Title**: random.sample inference crashes on uninferable sequence elements

The inference logic for `random.sample` currently crashes with a `TypeError` when the sequence being sampled contains elements that cannot be inferred (i.e., `Uninferable` objects). This typically happens when the sequence is constructed using variables or expressions that `astroid` cannot resolve.

The inference should be updated to check the elements of the inferred sequence. If any element is uninferable, the specialized inference should bail out and fall back to the default inference behavior (returning `Uninferable` for the call).

```python
import random
# If 'b' is undefined or uninferable, this currently crashes astroid's brain for random
random.sample([b], 1)
```

**Files to modify**: astroid/brain/brain_random.py