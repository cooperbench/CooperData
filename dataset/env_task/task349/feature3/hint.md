Add a `Getter func(string) string` field to the `Options` struct in `env.go`. Two places need updating:

- `getOr` currently takes `envs map[string]string` as its last argument — change that parameter to accept the full `Options` struct, then at the top of the function check `opts.Getter != nil` first; if so, call it and treat an empty-string return as "not found" (falling through to `envDefault`). Only fall back to `opts.Environment` when no `Getter` is set.
- `getRawEnv` (used during `expand` resolution) also needs the same `Getter`-first guard before it falls back to `opts.Environment`.

`Getter` must take precedence over `Environment`, and returning `""` from `Getter` counts as a missing value (triggering `envDefault` if present). Update the call site in `get` that currently passes `opts.Environment` directly to `getOr` to pass `opts` instead.

File: `env.go`
