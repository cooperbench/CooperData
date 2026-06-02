**Title**: Use Completion type alias for shell completion results

**Pull Request Details**

**Description**:
This change introduces a `Completion` type alias for strings and updates the shell completion API to use it instead of raw string slices. This allows for better documentation and formalizes support for completion choices that include optional textual descriptions.

**Technical Background**:
In the Cobra CLI library, shell completions were previously handled using standard `string` slices. While functional, this didn't explicitly signal support for the "choice + description" format (where a tab character separates the two). By introducing a dedicated type alias, the API becomes more self-documenting and provides a clearer path for future completion-related enhancements.

**Solution**:
A new `Completion` type alias for `string` was added to `completions.go`. The `Command` struct's `ValidArgs` field and the `CompletionFunc` signature were updated to use `[]Completion`. Because `Completion` is a type alias for `string`, this change maintains source compatibility while improving the descriptive nature of the code. Helper functions like `NoFileCompletions` and `FixedCompletions` were also updated to match the new signatures.

**Files Modified**
- `command.go`
- `completions.go`