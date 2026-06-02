**Title**: Inference for random.uniform and random.random

Astroid currently supports inference for `random.sample` but does not handle `random.uniform` or `random.random`. These calls should be inferable as constant values to improve static analysis of code using the `random` module.

`random.uniform(a, b)` should infer to a `nodes.Const` float value when both arguments are numeric constants (int or float). If the call does not have exactly two arguments, or if the arguments cannot be inferred as numeric constants, the result should be `Uninferable`.

`random.random()` should infer to a `nodes.Const` float value between 0.0 and 1.0. If any arguments are provided to the call, it should return `Uninferable`.

The logic used to identify calls to `random.sample` should be generalized to support these new functions during registration.

**Files to modify**: astroid/brain/brain_random.py