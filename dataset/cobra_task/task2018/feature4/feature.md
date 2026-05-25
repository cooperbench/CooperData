**Title**: Configurable Path Separator for CommandPath

**Pull Request Details**

**Description**:
This change introduces a `PathSeparator` field to the `Command` struct, allowing developers to customize the character used to join command names in a full command path. It enables flexible path formatting while maintaining the default space-separated behavior.

**Technical Background**:
In Cobra, the `CommandPath()` method is used to generate the full string representation of a command's hierarchy (e.g., `root sub command`). Previously, the space separator was hardcoded, which limited developers who needed to represent command paths using different conventions, such as colons or hyphens, for documentation or specific CLI styles.

**Solution**:
A new `PathSeparator` string field was added to the `Command` struct. The `CommandPath()` method was refactored to check if the current command has a custom separator defined; if so, it uses that string to join the parent's path with the current command name. If no separator is specified, it defaults to the standard space `" "`.

**Files Modified**
- `command.go`