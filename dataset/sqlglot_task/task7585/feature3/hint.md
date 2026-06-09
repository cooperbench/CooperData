Three small changes across three files:

- In `sqlglot/expressions/core.py`, add a new `Approximate` expression class (just `arg_types = {"this": True}`) near `ApproxDistinct`, and add an `"expressions": False` slot to `ApproxDistinct.arg_types` so it can hold additional columns beyond the first.
- In `sqlglot/parsers/redshift.py`, update `_parse_approximate_count` to (1) pass `expressions=func.this.expressions[1:]` when building `ApproxDistinct`, and (2) add a fallback: if the parsed function is any `exp.Func` or `exp.WithinGroup`, wrap it in `exp.Approximate` instead of retreating. If the function matches neither case, still retreat.
- In `sqlglot/generators/redshift.py`, update the `exp.ApproxDistinct` lambda to use `self.format_args(e.this, *e.args.get('expressions', []))` so multi-column output is comma-separated, and add a new entry for `exp.Approximate` that outputs `APPROXIMATE {self.sql(e.this)}`.

`SELECT APPROXIMATE + 1` (where APPROXIMATE is treated as a column identifier rather than a keyword) must round-trip as-is, so the retreat path must remain intact for non-function cases.

Files: `sqlglot/expressions/core.py`, `sqlglot/parsers/redshift.py`, `sqlglot/generators/redshift.py`
