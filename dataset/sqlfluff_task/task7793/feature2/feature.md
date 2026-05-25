**Title**: Enhance dbt RelationEmulator and built-in mocks for better dbt compatibility

The `RelationEmulator` class, used to mock dbt relations (like `ref`, `source`, and `this`) during Jinja templating, currently uses hardcoded values for schema and database and lacks some common dbt relation properties.

`RelationEmulator` should be updated to:
- Accept `identifier`, `schema`, and `database` as optional arguments in its constructor, defaulting to `"this_model"`, `"this_schema"`, and `"this_database"` respectively.
- Provide a `.table` property that acts as an alias for `.identifier`.
- Support subscripting (e.g., `relation["key"]`), returning the relation instance itself to allow for more complex dbt-like syntax.
- Ensure that accessing any unknown attribute returns the relation instance, except for attributes starting with `is_`, which should return `True`.

The dbt built-in functions should be updated as follows:
- `ref()`: Should support both one and two arguments. If two arguments are provided, the first is treated as the `database` and the second as the `identifier`. If only one is provided, it is the `identifier`.
- `source()`: Should map the first argument to `schema` and the second to `identifier`. Previously, these were concatenated into a single identifier.

```jinja
{# Example of desired behavior #}
{{ ref('my_db', 'my_model').database }}  {# should return 'my_db' #}
{{ source('my_src', 'my_tbl').schema }}  {# should return 'my_src' #}
{{ this.table }}                         {# should return 'this_model' #}
{{ ref('my_model')['anything'].table }}  {# should return 'my_model' #}
```

**Files to modify**: src/sqlfluff/core/templaters/builtins/dbt.py