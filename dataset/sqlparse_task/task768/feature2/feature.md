**Title**: Support IGNORE/RESPECT NULLS in Function tokens

SQL functions, particularly window functions like `LEAD()`, `LAG()`, or `FIRST_VALUE()`, can include an `IGNORE NULLS` or `RESPECT NULLS` clause. Currently, `sqlparse` does not include these clauses within the `Function` token group, often leaving them as separate tokens or incorrectly terminating the function group at the closing parenthesis.

The grouping logic should be updated to include `IGNORE NULLS` or `RESPECT NULLS` (case-insensitive) as part of the `Function` token when they follow the function's arguments. If an `OVER` clause follows these, the entire sequence should be grouped into the `Function` token.

The `Function` class should be updated with the following:

- `get_parameters()`: This method should be updated to correctly locate the function's parameters (within the parentheses) even when the function includes a `NULLS` clause or an `OVER` clause. It should no longer assume the parentheses are the final tokens in the list.
- `get_ignore_respect_nulls()`: A new public method that returns the string `"IGNORE NULLS"` or `"RESPECT NULLS"` (normalized to uppercase) if the clause is present in the function, or `None` otherwise.

```python
# Example behavior
sql = "SELECT LEAD(col1) IGNORE NULLS OVER (PARTITION BY col2) FROM table"
parsed = sqlparse.parse(sql)[0]
# The token for "LEAD(col1) IGNORE NULLS OVER (PARTITION BY col2)" should be a Function
func = next(t for t in parsed.tokens if isinstance(t, sqlparse.sql.Function))

func.get_ignore_respect_nulls()  # Returns "IGNORE NULLS"
params = func.get_parameters()   # Returns tokens for [col1]
```

Note: The `IGNORE` or `RESPECT` keywords should only be grouped as part of this clause if they are immediately followed by the `NULLS` keyword.

**Files to modify**: sqlparse/engine/grouping.py, sqlparse/sql.py