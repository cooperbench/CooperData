Three files to touch:

- `sqlglot/expressions/aggregate.py`: Add `class ApproxMedian(Median): pass` right after the existing `Median` class, and add a `"continuous": False` key to `ApproxQuantile.arg_types`.
- `sqlglot/parsers/redshift.py`: Extend `_parse_approximate_count` (which already handles `APPROXIMATE COUNT(DISTINCT ...)`) to also handle the cases where the parsed function is a `Median` (→ `ApproxMedian`) or a `WithinGroup` wrapping a `PercentileCont`/`PercentileDisc` (→ `ApproxMedian` when it's `PERCENTILE_CONT(0.5)`, otherwise `ApproxQuantile` with `continuous` set accordingly). Make sure to capture the ordered expression's `.this` as the `this` argument.
- `sqlglot/generators/redshift.py`: Add `PREFER_APPROXIMATE_MEDIAN = True` as a class attribute, map `exp.ApproxMedian` in `TRANSFORMS` to emit `APPROXIMATE MEDIAN(...)`, and add an `approxquantile_sql` method that emits `APPROXIMATE MEDIAN(x)` when `PREFER_APPROXIMATE_MEDIAN` is True and the quantile is continuous `0.5`, otherwise emits `APPROXIMATE PERCENTILE_CONT/DISC(...) WITHIN GROUP (ORDER BY ...)` using the existing `PercentileCont`/`PercentileDisc` + `WithinGroup` expressions.

Key requirements: `ApproxMedian` must be a subclass of `Median` (not just `Expression`). `PREFER_APPROXIMATE_MEDIAN` must be a real class-level attribute so it can be toggled without affecting the default. When comparing the quantile to 0.5, use `exp.Literal.number(0.5)` equality, not a float cast.

Files: `sqlglot/expressions/aggregate.py`, `sqlglot/parsers/redshift.py`, `sqlglot/generators/redshift.py`
