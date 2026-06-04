Add a `DefaultFlagCompletionFunc` field to the `Command` struct in `command.go` — same signature as `ValidArgsFunction`. Then update two places in `completions.go`:

- In `GetFlagCompletionByName`, after the flag lookup succeeds, call `GetFlagCompletion(flag)` and return it if found; otherwise fall back to `c.DefaultFlagCompletionFunc` if non-nil, else return `nil, false`. A nonexistent flag must still return `nil, false` before any fallback is considered.
- In `getCompletions`, after reading `flagCompletionFunctions[flag]` under the read lock, check whether `completionFn` is nil and, if so, assign `finalCmd.DefaultFlagCompletionFunc` as the fallback before the function is invoked.

Files: `command.go`, `completions.go`
