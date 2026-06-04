All changes are in `RelationEmulator` and the `DBT_BUILTINS` dict in `src/sqlfluff/core/templaters/builtins/dbt.py`.

- `RelationEmulator.__init__` currently only accepts `identifier`; add `schema` and `database` as keyword args (defaulting to `"this_schema"` and `"this_database"`) and assign them as instance attributes instead of class-level attributes.
- Add a `table` property that simply returns `self.identifier`.
- Add a `__getitem__` method that returns `self` for any key (enables `relation["key"]` syntax).
- In `DBT_BUILTINS`, update the `ref` lambda: when two positional args are given, the first is `database` and the second is `identifier`; when one arg is given, it is `identifier` and `database` defaults to `"this_database"`. The existing `args[-1]` trick for identifier already handles both cases.
- Update the `source` lambda: instead of concatenating `source_name` and `table` into a single identifier string, pass `identifier=table` and `schema=source_name` separately.

File: `src/sqlfluff/core/templaters/builtins/dbt.py`
