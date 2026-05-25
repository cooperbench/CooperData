**Title**: Refactor dbt built-ins and enhance RelationEmulator

The dbt templating built-ins are currently defined in a static dictionary. This should be refactored to use a registry system to allow for cleaner registration of mock functions and objects.

The `RelationEmulator` class, which mocks dbt relations (like `this`, `ref()`, and `source()`), should be expanded:
- It should accept optional `schema` and `database` arguments in its constructor.
- It should provide `table` and `name` properties as aliases for the `identifier`.
- It should implement a `render()` method that returns the string representation of the relation.
- It should support subscripting (e.g., `relation['something']`), returning the emulator instance itself.

The behavior of several built-in mocks should be updated:
- `ref()` should support two positional arguments. If two are provided, the first is treated as the `database` and the second as the `identifier`. If only one is provided, it is the `identifier`.
- `source(source_name, table_name)` should set the `schema` of the resulting relation to the `source_name` argument. The `identifier` should remain as `f"{source_name}_{table_name}"` for backward compatibility.
- A new `doc()` built-in should be added. It should accept one or two arguments (an optional package name and the doc name) and return the doc name prefixed with `doc_`.

The `DBT_BUILTINS` dictionary should be populated via a registry that supports registering callables (using decorators) and objects.

**Files to modify**: src/sqlfluff/core/templaters/builtins/dbt.py