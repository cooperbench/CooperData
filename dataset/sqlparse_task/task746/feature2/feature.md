**Title**: group_order should include COLLATE tokens in Identifier groups

Currently, the grouping engine identifies `ASC` and `DESC` keywords and groups them with their preceding identifiers or numbers. However, it does not handle the `COLLATE` keyword. This results in fragmented tokens when a collation is specified in an `ORDER BY` clause or similar expression.

The grouping logic should be updated to treat `COLLATE` (and the token immediately following it, which specifies the collation name) as part of the preceding `Identifier`. 

Specifically:
- When a `COLLATE` keyword is encountered, if it is preceded by an `Identifier` or `Number` and followed by another token, the preceding token, the `COLLATE` keyword, and the following token should be grouped into a single `Identifier`.
- This should work in conjunction with `ASC` and `DESC` keywords. For example, both `col COLLATE 'utf8_bin' ASC` and `col ASC COLLATE 'utf8_bin'` should result in a single `Identifier` group containing all components.
- The grouping should be applied recursively to handle nested expressions, such as those within parentheses.
- If `COLLATE` appears without a preceding identifier/number or without a following value (e.g., at the very end of a string), it should remain ungrouped.

```python
# Example behavior:
# Input: "ORDER BY col COLLATE 'utf8_bin' ASC"
# The resulting token list should contain a single Identifier 
# with the value "col COLLATE 'utf8_bin' ASC"
```

**Files to modify**: sqlparse/engine/grouping.py