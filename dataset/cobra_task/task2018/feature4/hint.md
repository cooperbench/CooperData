Add a `PathSeparator string` field to the `Command` struct in `command.go`, then refactor `CommandPath()` to use it. The method should check the current command's `PathSeparator`; if empty, fall back to `" "`. The separator is per-command — each level in the hierarchy uses its own separator when joining its parent's path with its own name, so a child with no separator set still defaults to space even if its parent has a custom separator. Make sure the no-parent case still returns just `c.Name()`.

File: `command.go`
