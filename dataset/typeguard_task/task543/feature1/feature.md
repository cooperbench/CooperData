**Title**: Fix forward reference resolution on Python 3.14 and support typing.Required

On Python 3.14, `ForwardRef.evaluate()` has become stricter, requiring all referenced names to be present in the provided globals and locals dictionaries. Currently, when resolving forward references, the caller's execution context (from `TypeCheckMemo`) is passed. This causes a `NameError` if a forward reference refers to a type that exists in the module where the type was defined but is not available in the caller's local or global scope.

Resolution should be updated to prioritize the module where the `ForwardRef` was defined. If a `ForwardRef` has a module context available, `evaluate()` should first be called without explicit globals or locals to allow it to resolve within its own module. If this fails with a `NameError`, it should fall back to the existing behavior of using the caller's namespace for backwards compatibility. This ensures that `TypedDict` or other structures with forward references to module-local classes can be checked even if the caller has not imported those classes.

Additionally, `typing.Required` should be handled and "unpacked" during type checking in the same way as `typing.NotRequired`. This ensures that items wrapped in `Required` within a `TypedDict` are correctly validated against their underlying type.

**Files to modify**: src/typeguard/_utils.py