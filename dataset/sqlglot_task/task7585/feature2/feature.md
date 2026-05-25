**Title**: Support Redshift APPROXIMATE PERCENTILE functions in ApproxQuantile

Redshift supports approximate percentile calculations using a specific syntax: `APPROXIMATE PERCENTILE_CONT(quantile) WITHIN GROUP (ORDER BY column)` and `APPROXIMATE PERCENTILE_DISC(quantile) WITHIN GROUP (ORDER BY column)`. Currently, these are not correctly parsed into or generated from SQLGlot's `ApproxQuantile` expression.

The `ApproxQuantile` expression should be updated to include a `continuous` boolean argument in its `arg_types`. This allows the expression to distinguish between continuous (`PERCENTILE_CONT`) and discrete (`PERCENTILE_DISC`) distributions.

In the Redshift dialect:
- The parser should be updated to handle the `APPROXIMATE` keyword when followed by `PERCENTILE_CONT` or `PERCENTILE_DISC` inside a `WITHIN GROUP` clause. These should be mapped to an `ApproxQuantile` expression where the `this` argument is the column from the `ORDER BY` clause, the `quantile` is the function argument, and `continuous` is set based on the specific function used.
- The generator should be updated to produce the `APPROXIMATE <FUNC>(<QUANTILE>) WITHIN GROUP (ORDER BY <COLUMN>)` syntax when encountering an `ApproxQuantile` expression.

```python
# Target behavior for Redshift
sql = "APPROXIMATE PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY totalprice)"

# Parsing the above should yield:
# ApproxQuantile(this=Column(totalprice), quantile=Literal(0.5), continuous=True)

# Generating from expression:
expr = exp.ApproxQuantile(this=exp.to_column("totalprice"), quantile=exp.Literal.number(0.5), continuous=False)
expr.sql("redshift") 
# Should return: "APPROXIMATE PERCENTILE_DISC(0.5) WITHIN GROUP (ORDER BY totalprice)"
```

**Files to modify**: sqlglot/expressions/aggregate.py, sqlglot/generators/redshift.py, sqlglot/parsers/redshift.py