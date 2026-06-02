**Title**: Redshift support for APPROXIMATE PERCENTILE_DISC round-trip

Redshift supports an approximate version of the `PERCENTILE_DISC` inverse distribution function. Currently, the Redshift parser only recognizes the `APPROXIMATE` keyword when it precedes `COUNT(DISTINCT ...)`. If it encounters `APPROXIMATE PERCENTILE_DISC`, it fails to parse the expression correctly, often resulting in a `ParseError` or leaving `APPROXIMATE` as a stranded alias/identifier.

The Redshift dialect should support round-tripping the following syntax:
`APPROXIMATE PERCENTILE_DISC(quantile) WITHIN GROUP (ORDER BY column)`

This syntax should be mapped to the internal `ApproxQuantile` expression. 
- During parsing: When `APPROXIMATE` is followed by a `PERCENTILE_DISC` function within a `WITHIN GROUP` clause, the parser should extract the quantile and the ordered field into an `ApproxQuantile` expression.
- During generation: An `ApproxQuantile` expression should produce the `APPROXIMATE PERCENTILE_DISC(...) WITHIN GROUP (ORDER BY ...)` string for the Redshift dialect.

```sql
-- Should parse to ApproxQuantile(this=totalprice, quantile=0.5)
SELECT APPROXIMATE PERCENTILE_DISC(0.5) WITHIN GROUP (ORDER BY totalprice)
```

**Files to modify**: sqlglot/generators/redshift.py, sqlglot/parsers/redshift.py