**Title**: Mocked dbt `var()` should support subscripting and attribute access

Currently, the mocked dbt `var()` builtin in the Jinja templater returns a plain string (`"item"`). When a template uses subscripting or attribute access on a variable—for example, `{{ var('my_var')['key'] }}` or `{{ var('my_var').attr }}`—the templater fails to resolve the value correctly. This often results in the expression evaluating to an empty string in the rendered SQL, which causes parse errors (`PRS`) and suppresses autofixes for the file.

The `var()` builtin should instead return a string-like placeholder object that emulates dbt's variable behavior during templating. This object should:

- Maintain string-like behavior, defaulting to the value `"item"`. It should support standard string operations such as equality, concatenation, casing (e.g., `.upper()`), and integer-based indexing or slicing.
- Support string-based subscripting (e.g., `var['key']`) and attribute access (e.g., `var.attribute`). Instead of failing or returning `None`, these operations must return the very same placeholder object, i.e. both `var['key'] is var` and `var.attribute is var` are true, so that deeply nested access like `var['a']['b'].c` keeps resolving to that same placeholder.

This ensures that complex dbt variable references do not collapse to empty strings, allowing the resulting SQL to be parsed and fixed correctly.

```sql
-- Currently: templates to "select  , 1" (causing PRS error)
-- Should: templates to "select item , 1" (validating the SQL structure)
select {{ var('123')['123'] }} , 1
```

**Files to modify**: src/sqlfluff/core/templaters/builtins/dbt.py