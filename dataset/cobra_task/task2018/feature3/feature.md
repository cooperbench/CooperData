**Title**: Support including version information in CommandPath

**Pull Request Details**

**Description**:
This change introduces a new configuration option to the `Command` struct that allows developers to include version strings in the output of `CommandPath()`. When enabled, command paths will be formatted as `name@version`.

**Technical Background**:
The `CommandPath()` method is used to generate the full execution path of a command (e.g., `root sub`). In some CLI environments, especially those managing multiple tool versions or plugins, it is necessary to identify the specific version of each command in the hierarchy to ensure clarity in logs, usage strings, or debugging.

**Solution**:
A new boolean field `IncludeVersionInPath` was added to the `Command` struct. The `CommandPath()` implementation was updated to check this flag: if set to true and the command has a non-empty `Version` string, the version is appended to the command name using an `@` delimiter. Because `CommandPath()` is recursive, this allows for granular control over version display at any level of the command tree.

**Files Modified**
- `command.go`