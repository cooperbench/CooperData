**Title**: Propagate execution context to subcommands during help command execution

Currently, when a user requests help for a subcommand using the `help` command (e.g., `root help child`), the subcommand instance does not receive the execution context from the parent. This causes issues for custom help functions defined via `SetHelpFunc`, as `cmd.Context()` inside those functions returns a default background context instead of the specific context passed to `ExecuteContext`.

When the `help` command is invoked to display information for a specific subcommand, the subcommand should inherit the context of the command that is currently processing the help request. This propagation should occur before the help logic is triggered (e.g., before calling the help function or initializing help flags), but only if the subcommand does not already have a context assigned. 

This ensures that context-aware help implementations can access values (such as request IDs, logger instances, or security tokens) stored in the context during the initial command execution.

**Files to modify**: command.go