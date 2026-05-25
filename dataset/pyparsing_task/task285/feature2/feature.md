**Title**: delimitedList() should support min and max constraints

`delimitedList` currently matches one or more repetitions of an expression separated by a delimiter. It should be updated to support `min` and `max` keyword-only arguments to control the number of elements matched, similar to how other repetition helpers in pyparsing function.

- `min`: The minimum number of elements required. Defaults to `None` (which behaves as 1). If set to 0, the list should be optional.
- `max`: The maximum number of elements to match. Defaults to `None` (unlimited).

**Validation**:
- If `min` is provided and is less than 0, raise `ValueError("min must be >= 0")`.
- If both `min` and `max` are provided and `max` is less than `min`, raise `ValueError("max must be >= min")`.

**Behavior**:
- When `min` is 0, the expression should successfully match an empty string.
- When `max` is reached, the parser should stop consuming tokens even if more delimited items follow in the input.
- These constraints must work correctly when `combine=True` is used.
- If `min=0` and `max=0`, the helper should return an expression that matches an empty string (e.g., `Empty()`).

```python
from pyparsing import Word, nums, delimitedList

# Match between 2 and 3 comma-separated integers
expr = delimitedList(Word(nums), min=2, max=3)
expr.parseString("1,2")      # Returns ['1', '2']
expr.parseString("1,2,3,4")  # Returns ['1', '2', '3'] (stops at 3)
expr.parseString("1")        # Raises ParseException

# Optional list
opt_expr = delimitedList(Word(nums), min=0)
opt_expr.parseString("")     # Returns []
```

**Files to modify**: pyparsing/helpers.py