Two files need changes, both straightforward type-level additions.

In `completions.go`, add a `Completion` type alias (`type Completion = string`) just before the `CompletionFunc` typedef, and add a `CompletionWithDesc(choice, description string) Completion` helper that joins the two with a TAB (`"\t"`). Then update `CompletionFunc`, `NoFileCompletions`, and `FixedCompletions` to use `[]Completion` instead of `[]string`.

In `command.go`, change the `ValidArgs` field from `[]string` to `[]Completion`, and update the `ValidArgsFunction` closure inside `InitDefaultHelpCmd` to use `[]Completion` and call `CompletionWithDesc(subCmd.Name(), subCmd.Short)` instead of the raw `fmt.Sprintf` with `\t`.

Because `Completion` is a type alias (not a new type), existing callers that pass `[]string` literals remain compatible — make sure to use `=` in the alias declaration.

Files: `completions.go`, `command.go`
