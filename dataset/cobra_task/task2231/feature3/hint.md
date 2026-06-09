Add a `Completion` type alias for `string` in `completions.go`, just above the existing `CompletionFunc` type definition. Use a Go type alias (`type Completion = string`) so it stays fully interchangeable with `string` — no conversions needed anywhere. Then update every signature that previously used `[]string` for completion results to use `[]Completion` instead: `CompletionFunc`, `NoFileCompletions`, `FixedCompletions`, the `ValidArgs` field on `Command`, and the `ValidArgsFunction` closure inside `InitDefaultHelpCmd` in `command.go`.

Files: `completions.go`, `command.go`
