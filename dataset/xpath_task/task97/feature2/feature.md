**Title**: XPath sum() and number() functions should handle NaN, booleans, and whitespace

The XPath `sum()` and `number()` functions currently have inconsistent behavior regarding non-numeric strings, whitespace, and boolean types.

The `sum()` function should be updated to return `NaN` if any node in the provided node-set cannot be converted to a number. Previously, it would skip non-numeric nodes and return the sum of the valid ones. Additionally, `sum()` should return `NaN` if it is called with an unsupported type that is not a node-set, string, or number.

Numeric conversion (as used by the `number()` function and other numeric operations) should be improved:
- Strings should have leading and trailing whitespace trimmed before being parsed as numbers. Currently, strings with surrounding whitespace may result in `NaN`.
- Booleans should be supported: `true()` should convert to `1` and `false()` should convert to `0`.
- Node-sets should be converted to their string value and then parsed as a number (including whitespace trimming).

```xpath
sum(//price)          # Should return NaN if any price is "abc"
number("  123  ")     # Should return 123 (currently returns NaN)
number(true())        # Should return 1 (currently returns NaN)
```

**Files to modify**: func.go