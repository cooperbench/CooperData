All changes live in `func.go`. Add a helper `convertStringToNumber(s string) float64` that trims whitespace from the string before calling `strconv.ParseFloat`, returning `math.NaN()` on failure. Then thread this through two places:

- In `sumFunc`: use `convertStringToNumber` instead of `strconv.ParseFloat` when processing node-set values; if the result is NaN, return `math.NaN()` immediately rather than skipping. Also add a `default` case that returns `math.NaN()` (so unsupported types like booleans don't fall through to returning 0).
- In `asNumber`: replace the existing `string` and `query` branches to use `convertStringToNumber`, and add a `bool` branch that returns `1` for true and `0` for false. The `query` branch should convert the node-set to its string value via `asString` and then call `convertStringToNumber` on that.

The `number()` function routes through `asNumber`, so fixing that one function covers whitespace trimming and boolean support. `sum()` on a non-node-set, non-float64, non-string type (e.g. boolean) must return `NaN`, not panic.

File: `func.go`
