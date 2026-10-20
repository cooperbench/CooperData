**Title**: Enhance dbt object emulation for Jinja templating

The current `RelationEmulator` used to mock dbt objects (like `this`, `ref`, and `source`) is limited. It doesn't support subscripting (e.g., `this['schema']`) and lacks common dbt aliases like `.table`. Furthermore, `var()` returns a plain string, which causes templates to fail if they attempt to access attributes or keys on a variable (e.g., `var('my_var').attribute`).

A new base class `DbtMockObject` should be introduced to provide "infinite" attribute and item access for dbt-like objects. This object should:
- Return itself when called as a function.
- Return itself when an attribute is accessed, unless the attribute starts with `is_`, in which case it returns `True`.
- Return itself when subscripted (item access).
- Be marked as safe for Jinja (not altering data, safe callable).

`RelationEmulator` should inherit from this base and:
- Support `identifier`, `schema`, and `database` as initialization arguments, defaulting to `"this_model"`, `"this_schema"` and `"this_database"` respectively (as today).
- Provide a `.table` property as an alias for `.identifier`.
- Return the `identifier` when cast to a string.

A `DbtMockString` class should be created that inherits from both `str` and `DbtMockObject`. It should behave like a normal string for integer indexing or slicing, but behave like a `DbtMockObject` for non-integer keys or attribute access. Its default string value should be `"item"`.

The `DBT_BUILTINS` mapping should be updated to use these improved mocks:
- `ref` should map its first argument to `database` if two arguments are provided (cross-project ref), and its last argument to `identifier`. If only one argument is provided, `database` should default to `"this_database"`.
- `source` should map the first argument to `schema` and the second to `identifier`. Previously the two were concatenated into a single identifier, so `{{ source('my_schema', 'my_table') }}` now renders as `my_table`.
- `var` should return a `DbtMockString` instead of a standard string.

**Files to modify**: src/sqlfluff/core/templaters/builtins/dbt.py