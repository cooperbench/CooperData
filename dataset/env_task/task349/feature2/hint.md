The fix lives entirely in `getRawEnv` inside `env.go`. Right now, both the `rawEnvVars` lookup and the `Environment` lookup return their values as plain strings — they need to pass through `os.Expand` with `opts.getRawEnv` as the mapping function so references inside retrieved values are resolved recursively. Apply `os.Expand(..., opts.getRawEnv)` to the return value in both branches of that function (the early-return path and the fall-through path). This automatically handles the `envDefault` case too, since defaults flow through the same lookup.

File: `env.go`
