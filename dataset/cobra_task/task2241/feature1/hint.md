In `command.go`, find the `help` subcommand's `Run` function — specifically the `else` branch that handles a successfully resolved `cmd` (after the `TraverseArgs` call). Before the calls to `cmd.InitDefaultHelpFlag()` and `cmd.InitDefaultVersionFlag()`, propagate the parent's context down to the resolved subcommand: assign `cmd.ctx = c.ctx`, but only if `cmd.ctx` is currently `nil`. This ensures the subcommand's `Context()` returns the value passed to `ExecuteContext` rather than a background context, while not clobbering a context that was already set.

File: `command.go`
