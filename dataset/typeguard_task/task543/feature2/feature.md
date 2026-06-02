**Title**: Automatic resolution of "Self" in forward references and improved Annotated type naming

Currently, when type hints are provided as forward references (strings), the name `Self` is not automatically resolved unless it is explicitly present in the namespace. This can cause runtime type-checking failures for PEP 673-style hints in string form. Additionally, `get_type_name()` does not have specialized logic for `Annotated` types, leading to less descriptive type names in error messages or logs.

`TypeCheckConfiguration` should include a new boolean attribute `self_resolution`, which defaults to `True`. 

When `self_resolution` is enabled, the evaluation of forward references should automatically resolve the name `Self` to the class currently being type-checked (the "self type"). This resolution should only happen if:
1. A "self type" is available in the current context.
2. The name `Self` is not already defined in the global or local namespaces.

If `self_resolution` is `False`, or if `Self` is already defined, the existing resolution logic remains unchanged.

The `get_type_name()` utility should be updated to handle `typing.Annotated`. When encountering an `Annotated` type, it should return a string representation in the format `Annotated[<base_type_name>, <metadata_reprs>]`, where each metadata item is represented by its `repr()`.

```python
# Example of get_type_name behavior:
# get_type_name(Annotated[int, "info"]) -> "Annotated[int, 'info']"

# Example of Self resolution:
class Node:
    def add_child(self, child: "Self"): ... 
    # "Self" should resolve to Node during check if self_resolution=True
```

**Files to modify**: src/typeguard/_config.py, src/typeguard/_utils.py