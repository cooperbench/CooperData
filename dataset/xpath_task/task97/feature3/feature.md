**Title**: string-length() should count Unicode characters and number() should handle empty node sets as NaN

The XPath implementation currently has two inconsistencies with the XPath 1.0 specification regarding string and numeric conversions.

First, `string-length()` currently returns the number of bytes in a string rather than the number of Unicode characters (runes). Additionally, it does not correctly handle non-string arguments (like booleans or numbers) or empty node sets by converting them to their string representation before measurement.

Second, when a query resulting in an empty node set is passed to `number()` or used in a numeric context, it currently evaluates to `0`. It should instead evaluate to an empty string, which results in `NaN` when converted to a number.

```xpath
string-length("😊")
# Currently: 4 (bytes)
# Should be: 1 (character)

string-length(true())
# Should be: 4 ("true")

number(//nonexistent-node)
# Currently: 0
# Should be: NaN
```

**Files to modify**: func.go