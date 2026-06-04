Three coordinated changes needed:

- `sqlglot/expressions/aggregate.py`: Add `"continuous": False` to `ApproxQuantile.arg_types` alongside the existing `error_tolerance` entry.
- `sqlglot/parsers/redshift.py`: Extend `_parse_approximate_count` — after the existing `ApproxDistinct` branch, add a branch that checks whether the parsed function is a `WithinGroup` whose `this` is a `PercentileDisc` or `PercentileCont`. Pull the column from `func.expression.expressions[0].this` and the quantile from `func.this.this`, then build an `ApproxQuantile` with `continuous=isinstance(func.this, exp.PercentileCont)`. Don't forget to keep the `self._retreat(index)` fallback at the end.
- `sqlglot/generators/redshift.py`: Add `approxquantile_sql`. If `expression.args.get("continuous")` is truthy use `exp.PercentileCont`, otherwise `exp.PercentileDisc`, wrapping the quantile as the `this` arg. Then delegate to the existing `WithinGroup` generator with an `APPROXIMATE ` prefix: `"APPROXIMATE " + self.sql(exp.WithinGroup(this=quantile_func, expression=exp.Order(...)))`.

Generated output must exactly match `APPROXIMATE PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY totalprice)` (and the `_DISC` variant) — casing and spacing included.

Files: `sqlglot/expressions/aggregate.py`, `sqlglot/parsers/redshift.py`, `sqlglot/generators/redshift.py`
