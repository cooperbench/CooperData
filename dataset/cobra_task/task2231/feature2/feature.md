**Title**: Introduce Completion type alias and helper for shell completions

**Pull Request Details**

**Description**:
This change introduces a `Completion` type alias and a `CompletionWithDesc` helper function to standardize how shell completions and their descriptions are handled. It updates existing completion functions and the `ValidArgs` field to use this new type, improving API clarity.

**Technical Background**:
In CLI applications, shell completions often require both a suggestion and a brief description. Previously, this was handled using raw strings where the description was appended using a TAB delimiter, but this implementation detail was not explicitly typed or documented in the API. Using a type alias and dedicated helper improves code readability and provides a clear, discoverable way for developers to include descriptions in their completion logic.

**Solution**:
The implementation defines `Completion` as a type alias for `string` and provides a `CompletionWithDesc` function to correctly format suggestions with descriptions. Because `Completion` is a true Go type alias, `Completion` and `string` values (and `[]Completion` and `[]string` slices) stay mutually assignable in both directions. `CompletionWithDesc(choice string, description string) Completion` returns the choice and the description joined by a single TAB character, with the TAB always present, even when the description is empty. The `ValidArgs` field in the `Command` struct and the `CompletionFunc` signature were refactored to use `[]Completion` instead of `[]string`. Additionally, the default help command was updated to utilize the new helper function when generating completions for subcommands.

**Files Modified**
- `command.go`
- `completions.go`