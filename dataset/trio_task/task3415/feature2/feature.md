**Title**: Enhance RunVar with factories, add Path.walk and is_relative_to, and improve asyncgen naming

`RunVar.get()` (in `trio.lowlevel`) currently only accepts an optional `default` value. It should be updated to support a `default_factory` keyword-only argument. If the `RunVar` has no value and a `default_factory` is provided, the factory should be called, the resulting value should be stored in the `RunVar` via `set()`, and then returned. Providing both `default` and `default_factory` to `get()` should raise a `ValueError`. A new method `get_or_set(default_factory)` should be added as a convenience wrapper for `get(default_factory=default_factory)`.

```python
rv = RunVar("rv")
# If rv is unset, calls list(), sets rv to [], and returns []
val = rv.get(default_factory=list) 
```

`trio.Path` should be updated with methods matching modern `pathlib` behavior. It should implement `is_relative_to(*other)`, returning a boolean indicating if the path is a subpath of the provided argument. It should also implement `walk(topdown=True, on_error=None, follow_symlinks=False)` as an async iterator. This method should yield tuples of `(dirpath, dirnames, filenames)` where `dirpath` is a `trio.Path` instance. The `as_uri()` method should also be updated to ensure it correctly handles the path representation by using the underlying path's URI conversion logic.

```python
async for root, dirs, files in trio.Path(".").walk():
    assert isinstance(root, trio.Path)
```

The utility function `name_asyncgen` should provide more descriptive output. Previously it only included the module name; it should now include the filename of the code object, formatted as `module_name (at filename)`. If the module name cannot be determined, it should fall back to `<filename>`.

**Files to modify**: src/trio/_core/_local.py, src/trio/_path.py, src/trio/_util.py