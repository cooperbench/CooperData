**Title**: Add Experimental flag to Command struct

**Pull Request Details**

**Description**:
This patch introduces an `Experimental` boolean field to the `Command` struct, allowing developers to explicitly mark specific commands as experimental. When enabled, the command's path and usage line are automatically prefixed with an "[EXPERIMENTAL]" label.

**Technical Background**:
In CLI development, it is often necessary to expose preview features while signaling to users that the interface or behavior is not yet stable. Previously, developers had to manually modify usage strings or documentation to indicate experimental status, which was inconsistent across different commands and subcommands.

**Solution**:
A new `Experimental` boolean field was added to the `Command` struct. The `CommandPath()` and `UseLine()` methods were updated to detect this flag and prepend the string `[EXPERIMENTAL] ` to their respective outputs. The implementation includes a check using `strings.HasPrefix` to ensure that the prefix is not redundantly added if it is already present (for example, when a subcommand inherits the experimental status from its parent).

**Files Modified**
- `command.go`