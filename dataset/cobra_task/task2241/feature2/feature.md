**Title**: Add dynamic command availability filtering via context

**Pull Request Details**

**Description**:
This change introduces the `IsAvailableFilter` field to the `Command` struct, allowing developers to dynamically hide or show commands based on the execution context. It also improves context propagation throughout the command hierarchy to support these dynamic checks.

**Technical Background**:
Previously, Cobra commands could only be hidden statically using the `Hidden` property or by marking them as `Deprecated`. In complex CLI applications, command availability often depends on runtime state—such as user permissions, configuration settings, or environment variables—which are typically stored within a `context.Context`. There was no native way to evaluate these conditions during help generation or command discovery.

**Solution**:
The implementation adds an `IsAvailableFilter` function to the `Command` struct that accepts a `context.Context` and returns a boolean. The `IsAvailableCommand()` method was updated to check this filter. To ensure the filter has access to the correct data, the `Context()` method was modified to recursively search up the parent command tree for a valid context. Additionally, the help command logic was updated to propagate context to subcommands and verify their availability before displaying help topics, ensuring that dynamically hidden commands do not appear in help output.

**Files Modified**
- `command.go`