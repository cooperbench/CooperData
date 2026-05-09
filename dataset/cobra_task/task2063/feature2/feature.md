**Title**: RegisterFlagCompletionPattern for bulk flag completion registration

Currently, shell completion functions must be registered for each flag individually using `RegisterFlagCompletionFunc`. This is repetitive when multiple flags (e.g., `--src-dir`, `--dest-dir`, `--config-dir`) require the same completion logic.

`Command` should provide a new method `RegisterFlagCompletionPattern(pattern string, f func(cmd *Command, args []string, toComplete string) ([]string, ShellCompDirective)) error`. This allows registering a single completion function for all flags matching a shell-style glob pattern (using `filepath.Match` logic).

```go
// Example: Registering a completion function for all flags ending in "-dir"
err := cmd.RegisterFlagCompletionPattern("*-dir", func(cmd *Command, args []string, toComplete string) ([]string, ShellCompDirective) {
    return []string{"/tmp", "/home"}, ShellCompDirectiveFilterDirs
})
```

If a pattern is malformed, `RegisterFlagCompletionPattern` should return an error.

When resolving a completion function for a flag:
1. Specific registrations made via `RegisterFlagCompletionFunc` take precedence.
2. If no specific registration exists, the flag name should be checked against registered patterns in the order they were defined.
3. The first matching pattern's function is used.

This resolution logic should be reflected in both the internal completion engine and the public `GetFlagCompletionByName` method.

**Files to modify**: command.go, completions.go