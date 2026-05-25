**Title**: Introduce Completion type and description helper for shell completions

**Pull Request Details**

**Description**:
This patch introduces a `Completion` type alias and a `CompletionWithDesc` helper function to simplify the creation of shell completion suggestions with descriptions. It updates the `CompletionFunc` signature and related utilities to use this new type, improving API clarity and discoverability.

**Technical Background**:
Cobra's shell completion system supports providing descriptions alongside completion choices by using a TAB-delimited format (e.g., `choice\tdescription`). Previously, developers had to manually format these strings or work with raw `string` slices, which lacked semantic meaning in the API and made the feature harder to discover for users unfamiliar with the underlying protocol.

**Solution**:
The implementation defines `Completion` as a type alias for `string` and updates the `CompletionFunc` signature to return `[]Completion`. A new helper function, `CompletionWithDesc`, is provided to correctly format suggestions with their associated descriptions using the required TAB separator. Because `Completion` is a type alias, the change maintains compatibility with existing string-based logic while providing a more descriptive type for documentation and IDE assistance.

**Files Modified**
- `completions.go`