**Title**: Group NULLS FIRST and NULLS LAST keywords in ORDER BY clauses

In SQL, `ORDER BY` clauses can include `NULLS FIRST` or `NULLS LAST` to specify how null values are sorted. Currently, `sqlparse` only groups identifiers with ordering keywords like `ASC` and `DESC`. It should be updated to also group identifiers (or numbers, in the case of positional ordering) with `NULLS FIRST` and `NULLS LAST`.

When one of these keywords follows an `Identifier` or a `Number`, they should be combined into a single `Identifier` group. This ensures that the null ordering specification is correctly associated with the relevant column or expression. The null-ordering keyword must also be absorbed when the column already carries an `ASC`/`DESC` keyword, so that `ORDER BY col1 ASC NULLS FIRST` yields a single `Identifier` with the value `col1 ASC NULLS FIRST`. Furthermore, this grouping logic should be applied recursively to handle nested queries, so that `SELECT * FROM (SELECT a FROM t ORDER BY a DESC NULLS LAST)` likewise yields a single `Identifier` with the value `a DESC NULLS LAST` inside the subquery.

```sql
-- Currently: [Identifier(col1), Keyword(NULLS FIRST)]
-- Should be: [Identifier(col1 NULLS FIRST)]
SELECT col1 FROM mytable ORDER BY col1 NULLS FIRST
```

**Files to modify**: sqlparse/engine/grouping.py