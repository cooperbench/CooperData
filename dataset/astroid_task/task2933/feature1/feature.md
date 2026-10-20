**Title**: random.sample inference crashes on uninferable sequence elements

The inference logic for `random.sample` currently crashes with a `TypeError` when the sequence being sampled contains elements that cannot be inferred (i.e., `Uninferable` objects). This typically happens when the sequence is constructed using variables or expressions that `astroid` cannot resolve.

The inference should be updated to check the elements of the inferred sequence. If any element is uninferable, the specialized inference should bail out and fall back to the default inference behavior (returning `Uninferable` for the call).

```python
import random
# With 'b' undefined, the sequence this call receives infers to a list whose single
# element is `Uninferable`; this currently crashes astroid's brain for random.
random.sample(1*[b], 1)  # must infer to Uninferable
```

Note that an unresolved name is not by itself enough to trigger this: a plain list
literal infers to itself, keeping the unresolved name as an element node, so
`random.sample([b], 1)` still infers to a list node and must keep doing so. Only
sequences whose *inferred* value actually holds `Uninferable` elements (as above)
have to make the call infer to `Uninferable`.

**Files to modify**: astroid/brain/brain_random.py