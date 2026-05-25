**Title**: delimitedList() should support a stopOn expression

`delimitedList()` currently parses a sequence of expressions separated by a delimiter until the sequence is broken. There is no built-in way to terminate the list early based on a specific lookahead expression without manually constructing the `ZeroOrMore` logic.

`delimitedList()` should accept a keyword-only argument `stopOn`. This parameter should take a pyparsing expression. If this expression is encountered during parsing, the list should terminate and return the tokens matched up to that point. The check for `stopOn` should occur before matching each delimiter and before matching each subsequent item in the list.

The string representation of the expression (the value used in `setName()`) should be updated to include `(stopOn=...)` when the parameter is provided.

```python
import pyparsing as pp

# Standard behavior
expr = pp.delimitedList(pp.Word(pp.alphas))
expr.parseString("a,b,STOP") # -> ["a", "b", "STOP"]

# With stopOn
stop_expr = pp.Literal("STOP")
expr_with_stop = pp.delimitedList(pp.Word(pp.alphas), stopOn=stop_expr)
expr_with_stop.parseString("a,b,STOP") # -> ["a", "b"]
```

The implementation should support both the default behavior and the `combine=True` mode. When `combine` is enabled, the returned expression should still be wrapped in `Combine`, producing a single string of matched tokens and delimiters up to the stop point.

**Files to modify**: pyparsing/helpers.py