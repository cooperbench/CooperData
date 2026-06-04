Two fixes needed in `func.go`, both touching how values are converted before measurement or numeric parsing.

- In `stringLengthFunc`, replace the current switch that handles `string` and `query` cases separately with a single call to `asString(t, ...)` on the evaluated argument, then count Unicode code points (runes) rather than bytes. Import `unicode/utf8` and use `utf8.RuneCountInString`. This makes `string-length("😊")` return 1, and non-string args like `true()` or `123` get coerced to their string forms (`"true"`, `"123"`) before counting.
- In `asNumber`, the `query` case currently selects the first node and returns 0 for an empty node set. Replace that with `asString(t, typ)` — let the existing `asString` helper handle the empty-node-set case (which returns `""`), then `strconv.ParseFloat("")` will fail and the function will fall through to return `NaN`.

Files: `func.go`
