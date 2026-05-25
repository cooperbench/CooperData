**Title**: Redshift support for APPROXIMATE MEDIAN and APPROXIMATE PERCENTILE functions

Redshift supports approximate aggregation functions for medians and quantiles, but these are currently not fully represented or correctly transformed in the Redshift dialect.

The following changes should be implemented:

1.  **New Expressions**:
    *   A new `ApproxMedian` expression should be added, inheriting from `Median`.
    *   The `ApproxQuantile` expression should be updated to support a `continuous` boolean argument.

2.  **Redshift Parsing**:
    *   The Redshift parser should handle the `APPROXIMATE` keyword when it precedes `MEDIAN(...)` or `PERCENTILE_CONT/DISC(...) WITHIN GROUP (ORDER BY ...)`.
    *   `APPROXIMATE MEDIAN(x)` should parse to `ApproxMedian`.
    *   `APPROXIMATE PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY x)` should be treated as an alias for `ApproxMedian`.
    *   Other `APPROXIMATE PERCENTILE_CONT/DISC` calls should parse to `ApproxQuantile`, capturing the quantile value and whether it is continuous (`PERCENTILE_CONT`) or discrete (`PERCENTILE_DISC`).

3.  **Redshift Generation**:
    *   `ApproxMedian` should generate `APPROXIMATE MEDIAN(...)`.
    *   `ApproxQuantile` should generate `APPROXIMATE PERCENTILE_CONT(...) WITHIN GROUP (ORDER BY ...)` if continuous, or `APPROXIMATE PERCENTILE_DISC(...) WITHIN GROUP (ORDER BY ...)` if discrete.
    *   By default, the generator should prefer `APPROXIMATE MEDIAN(x)` over the `PERCENTILE_CONT(0.5)` syntax when generating SQL for a continuous 0.5 quantile. This preference should be toggleable via a class-level configuration on the generator.

```python
# Example expected behavior
parse_one("APPROXIMATE MEDIAN(x)", read="redshift") 
# -> ApproxMedian(this=Column(this=Identifier(this="x")))

parse_one("APPROXIMATE PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY x)", read="redshift")
# -> ApproxMedian(this=Column(this=Identifier(this="x")))

parse_one("APPROXIMATE PERCENTILE_DISC(0.1) WITHIN GROUP (ORDER BY x)", read="redshift")
# -> ApproxQuantile(this=Column(this="x"), quantile=0.1, continuous=False)
```

**Files to modify**: sqlglot/expressions/aggregate.py, sqlglot/generators/redshift.py, sqlglot/parsers/redshift.py