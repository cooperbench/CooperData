Two changes needed in `src/typeguard/_utils.py`, both small:

- In the Python 3.14 branch of `evaluate_forwardref`, add a guard before the existing `forwardref.evaluate(globals=..., locals=..., type_params=())` call: if the `ForwardRef` has a `__forward_module__` attribute set, first attempt `forwardref.evaluate(type_params=())` without explicit globals/locals (letting it resolve in its own module). Catch `NameError` and fall through to the existing call as a backwards-compat fallback.
- In the type-checking logic that strips `NotRequired` wrappers off `TypedDict` fields, add the same treatment for `typing.Required` — unwrap it to its inner type so the underlying type is what actually gets checked.

The forward-ref fix must not raise `NameError` when a `TypedDict` field references a class that exists only in the defining module's namespace and is not imported in the caller's scope. The `Required` unwrapping must correctly validate the wrapped type (wrong-typed values must still fail type checking).

File: `src/typeguard/_utils.py`
