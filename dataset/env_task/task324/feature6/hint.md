Add a `Trim bool` field to the `FieldParams` struct and wire it up in `parseFieldParams` — add a `"trim"` case to the tag option switch (alongside `"expand"`, `"init"`, etc.) that sets `result.Trim = true`. Then in the `get` function, apply `strings.TrimSpace(val)` after the `expand` block but before storing into `opts.rawEnvVars`, so that trimming always runs last (after expansion). The default value path goes through the same `get` function, so default values with leading/trailing spaces will also be trimmed when the option is set.

File: `env.go`
