**Title**: XPath number() function should return NaN for empty node sets

Currently, converting an empty node set to a number results in `0`. This occurs when the `number()` function is applied to a path expression that selects no nodes.

The behavior should be changed to return `NaN` (Not-a-Number) when the input node set is empty, matching standard XPath expectations. This affects both explicit calls to `number()` and implicit conversions of node sets to numeric values during evaluations.

```xpath
number(//non-existent-node)
/* Currently returns 0; should return NaN */
```

**Files to modify**: func.go