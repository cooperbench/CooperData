**Title**: Support for Redshift APPROXIMATE keyword with multiple columns and generic functions

The Redshift dialect currently has limited support for the `APPROXIMATE` keyword, primarily handling `APPROXIMATE COUNT(DISTINCT ...)`. This support should be expanded to handle multiple columns within the `DISTINCT` clause and to allow the `APPROXIMATE` prefix for other aggregate functions and `WITHIN GROUP` constructs.

A new `Approximate` expression should be added to represent the generic `APPROXIMATE` prefix. The existing `ApproxDistinct` expression should be updated to accept an optional `expressions` list to support multiple arguments in the `DISTINCT` clause.

In the Redshift dialect:
- `APPROXIMATE COUNT(DISTINCT ...)` should parse into `ApproxDistinct`. If multiple columns are provided (e.g., `APPROXIMATE COUNT(DISTINCT a, b)`), they should all be captured.
- `APPROXIMATE` followed by other functions (like `SUM`, `MEDIAN`) or `WITHIN GROUP` expressions (like `PERCENTILE_CONT(...) WITHIN GROUP (...)`) should be parsed into the new `Approximate` expression wrapping the underlying function call.
- The generator should correctly output the `APPROXIMATE` keyword for both `ApproxDistinct` (including multiple arguments) and the generic `Approximate` wrapper.

```python
# Example of multi-column ApproxDistinct
# SELECT APPROXIMATE COUNT(DISTINCT a, b)
exp.ApproxDistinct(this=exp.column("a"), expressions=[exp.column("b")])

# Example of generic Approximate wrapper
# SELECT APPROXIMATE SUM(a)
exp.Approximate(this=exp.Sum(this=exp.column("a")))

# Example of WITHIN GROUP
# SELECT APPROXIMATE PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY a)
exp.Approximate(this=exp.WithinGroup(...))
```

**Files to modify**: sqlglot/expressions/core.py, sqlglot/generators/redshift.py, sqlglot/parsers/redshift.py