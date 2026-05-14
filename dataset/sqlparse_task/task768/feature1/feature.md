**Title**: Support for SQL OVER clauses in Function tokens

Currently, `sqlparse` does not correctly handle SQL window functions that use an `OVER` clause (e.g., `RANK() OVER (PARTITION BY x)`). The `OVER` clause is often left as a separate set of tokens rather than being grouped into the `Function` token. Furthermore, `Function.get_parameters()` assumes that the parameter list is the final token in the list, which is incorrect when an `OVER` clause follows the function call.

`Function` tokens should be grouped to include the trailing `OVER` clause. The `OVER` clause itself consists of the `OVER` keyword followed by either a window name (an `Identifier`) or a window specification (a `Parenthesis` block).

The `Function` class should be updated with the following behavior:
- `get_parameters()`: Should locate the `Parenthesis` token containing the function arguments by searching the token list, rather than strictly assuming it is the last token.
- `get_window()`: A new method that returns the window definition if an `OVER` clause is present. It should return the specific token representing the window (the `Identifier` or `Parenthesis` following the `OVER` keyword), or `None` if no `OVER` clause is attached to the function.

```python
# Example behavior:
# For 'foo(5) over (PARTITION BY c1)'
# The Function token should encompass the entire string.
func.get_parameters()  # Returns the token(s) for '5'
func.get_window()      # Returns the Parenthesis token for '(PARTITION BY c1)'

# For 'foo(5) over win1'
func.get_window()      # Returns the Identifier token for 'win1'
```

**Files to modify**: sqlparse/sql.py