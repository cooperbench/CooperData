All changes are in a single file. Refactor `RelationEmulator` by first introducing a `DbtMockObject` base class (with `unsafe_callable = False`, `alters_data = False`) whose `__call__` returns `self`, `__getattr__` returns `True` for names starting with `is_` and `self` otherwise, and `__getitem__` returns `self`. Then make `RelationEmulator(DbtMockObject)` accept `identifier`, `schema`, and `database` as constructor arguments (with defaults `"this_model"`, `"this_schema"`, `"this_database"`) and add a `table` property that returns `self.identifier`.

Also add a `DbtMockString(str, DbtMockObject)` class whose `__new__` defaults `value` to `"item"` and whose `__getitem__` delegates to `str.__getitem__` for `int`/`slice` keys but returns `self` for anything else.

In `DBT_BUILTINS`:
- `ref` lambda should pass `identifier=args[-1]` and `database=args[0] if len(args) > 1 else "this_database"` to `RelationEmulator`.
- `source` lambda should pass `identifier=table, schema=source_name` to `RelationEmulator`.
- `var` lambda should return `DbtMockString()` instead of the plain string `"item"`.

File: `src/sqlfluff/core/templaters/builtins/dbt.py`
