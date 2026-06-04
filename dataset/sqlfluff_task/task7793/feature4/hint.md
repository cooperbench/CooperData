All changes go in `src/sqlfluff/core/templaters/builtins/dbt.py`. You need to do three things:

- Introduce a `DbtBuiltinRegistry` class with `register_callable(name)` (returns a decorator that wraps the function in `FunctionWrapper` and stores it), `register_object(name, obj)`, and `get_builtins()` (returns a copy of the internal dict). Instantiate a module-level `registry`.
- Expand `RelationEmulator`: make `schema` and `database` constructor parameters (defaulting to `"this_schema"` and `"this_database"`), add `table` and `name` as `@property` aliases for `identifier`, add a `render()` method that returns `str(self)`, and add `__getitem__` returning `self`.
- Replace the static `DBT_BUILTINS` dict with decorated functions registered via `registry.register_callable(...)`. Key behavioral requirements: `ref` with two positional args treats the first as `database` and the second as `identifier`; `source(source_name, table_name)` sets `schema=source_name` and `identifier=f"{source_name}_{table_name}"`; `doc(*args)` returns `f"doc_{args[-1]}"` (so both one-arg and two-arg calls return the doc name prefixed with `doc_`); `this` is registered via `registry.register_object`. End with `DBT_BUILTINS = registry.get_builtins()`.

File: `src/sqlfluff/core/templaters/builtins/dbt.py`
