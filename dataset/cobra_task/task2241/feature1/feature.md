**Title**: Propagate Context to Subcommands in Help Functions

**Pull Request Details**

**Description**:
This change ensures that the execution context is correctly passed to subcommands when the `help` command is invoked. This allows custom help functions to access context-bound data during execution.

**Technical Background**:
Cobra's command execution flow typically manages context propagation, but the internal help logic was bypassing this for subcommands. This resulted in subcommands having a `nil` context when their help information was requested via the `help <subcommand>` pattern, preventing custom help functions from accessing metadata or cancellation signals stored in the context.

**Solution**:
Modified the help logic in `command.go` to explicitly flow the current command's context down to the target subcommand. If the target subcommand's context is `nil`, it is now initialized with the context of the command executing the help request before `cmd.Help()` is called.

**Files Modified**
- `command.go`