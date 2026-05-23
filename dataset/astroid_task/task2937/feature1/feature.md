**Title**: Fix crash in `random.sample` inference for `ClassDef` and `FunctionDef`

Inferring `random.sample` on collections of certain node types, such as `ClassDef` (e.g. `random.sample([dict], 1)`) or `FunctionDef` (e.g. `random.sample([len], 1)`), currently results in a crash.

The issue stems from how nodes are cloned during the inference of `random` module functions. The cloning logic currently assumes that all extra attributes of a node are valid arguments for that node's constructor. However, some node types have attributes that are set during or after initialization but are not accepted as `__init__` parameters (for example, `is_dataclass` on `ClassDef`).

The cloning logic in the `random` brain should be updated to:
1. Identify which attributes are valid parameters for the node's `__init__` method.
2. Pass only those valid parameters to the constructor when creating the new node.
3. Assign any remaining attributes to the new node instance after it has been initialized.

This ensures that nodes with complex initialization signatures can be safely cloned during `random` module inference without triggering `TypeError` exceptions.

**Files to modify**: astroid/brain/brain_random.py