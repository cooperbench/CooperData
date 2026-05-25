**Title**: group_order fails to group identifiers with ASC/DESC keywords in nested expressions

The `group_order` logic currently groups identifiers and their associated ordering keywords (`ASC` or `DESC`) at the top level of a token list, but it fails to do so when they appear inside nested structures. For example, in an expression like `(a desc)`, the identifier `a` and the keyword `desc` remain separate tokens within the parenthesis instead of being grouped into a single `Identifier` token.

`group_order` should be updated to process nested structures. When parsing SQL containing ordered identifiers within parentheses or other nested groups, the ordering keyword should be correctly associated with its preceding identifier.

```python
import sqlparse
from sqlparse import sql

# Current behavior:
p = sqlparse.parse('(a desc)')[0]
# The tokens inside the Parenthesis object are [Name('a'), Whitespace, Keyword('desc')]

# Desired behavior:
# The tokens inside the Parenthesis object should contain an Identifier('a desc')
```

**Files to modify**: sqlparse/engine/grouping.py