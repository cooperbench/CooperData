**Title**: Inference support for random.randint and random.randrange

The `random` module brain in `astroid` currently only provides inference for `random.sample`. It should be extended to support `random.randint` and `random.randrange`.

When these functions are called with constant integer arguments, `astroid` should be able to infer a `nodes.Const` integer result that falls within the expected range. 

- For `random.randint(a, b)`, it should infer an integer $N$ where $a \le N \le b$.
- For `random.randrange([start,] stop[, step])`, it should infer an integer from the corresponding range.
- If the arguments are not constant integers, or if the arguments are invalid for the function (e.g., `randint(10, 1)` or `randrange(5, 2)`), the inference should result in `util.Uninferable`.
- The inference should work whether the functions are called via attribute access (e.g., `random.randint(1, 5)`) or direct name access (e.g., `from random import randint; randint(1, 5)`).

The internal helper used to identify `random.sample` calls should be generalized to support these additional functions.

**Files to modify**: astroid/brain/brain_random.py