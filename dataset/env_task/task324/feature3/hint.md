All changes live in `env.go`. There are two separate things to implement:

- **Configurable tag names**: Add three new string fields to `Options` — `PrefixTagName`, `SeparatorTagName`, and `KeyValSeparatorTagName`. In `defaultOptions()`, initialize them to `"envPrefix"`, `"envSeparator"`, and `"envKeyValSeparator"` respectively. In `customOptions()`, add the same empty-string fallback pattern already used for `TagName`. Then propagate all three through `optionsWithEnvPrefix` and `optionsWithSliceEnvPrefix` (both return a literal `Options{}` — make sure the new fields are copied). Finally, replace the three hardcoded `sf.Tag.Get("envSeparator")`, `sf.Tag.Get("envKeyValSeparator")`, and `sf.Tag.Get("envPrefix")` calls with `sf.Tag.Get(opts.SeparatorTagName)` etc. — this requires threading `opts Options` into `handleSlice`, `handleMap`, and `set` instead of just `funcMap`.

- **Trim support**: Add a `Trim bool` field to `FieldParams`. Parse the `"trim"` option in `parseFieldParams` alongside the existing `"expand"` / `"init"` cases. In `get()`, after expansion and before recording into `rawEnvVars`, call `strings.TrimSpace(val)` when `fieldParams.Trim` is true.

When no custom tag names are supplied, all default behavior must remain identical — the defaults kick in via the fallback in `customOptions`.

File: `env.go`
