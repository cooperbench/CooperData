Add a `RequiredTagName string` field to `Options` in `env.go`. In `defaultOptions()`, set it to `"envRequired"`. In `customOptions()`, apply the same fallback-to-default pattern already used for `TagName`. Propagate `RequiredTagName` through both `optionsWithEnvPrefix` and `optionsWithSliceEnvPrefix` (mirror how `TagName` is copied in those functions).

In `parseFieldParams`, look up the field's struct tag using `opts.RequiredTagName` and set `Required` to `true` if `RequiredIfNoDef` is already true **or** if the tag exists and its value is `"true"`. A field tagged with `envRequired:"false"` must not be treated as required, and a field that is required but has an `envDefault` value must not error — the existing `HasDefaultValue` guard already handles the latter, so don't break it.

Files: `env.go`
