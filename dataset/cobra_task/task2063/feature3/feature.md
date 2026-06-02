**Title**: Command should support a default flag completion function

Currently, shell completion for flags only works if a completion function has been explicitly registered for a specific flag name. There is no mechanism to provide a fallback or "catch-all" completion logic for flags that do not have a specific function assigned.

The `Command` struct should include a new field, `DefaultFlagCompletionFunc`, which allows developers to define a global completion handler for the command's flags.

The behavior should follow this priority:
1. If a flag has a specific completion function registered (e.g., via `RegisterFlagCompletionFunc`), that function must be used.
2. If no specific function is registered for a flag, the command's `DefaultFlagCompletionFunc` should be used if it is defined.
3. If neither is defined, the default shell completion behavior (usually file completion) remains.

This fallback logic should be respected by both the internal completion engine and the public `GetFlagCompletionByName` method.

```go
// Example usage
cmd.DefaultFlagCompletionFunc = func(cmd *Command, args []string, toComplete string) ([]string, ShellCompDirective) {
    return []string{"option1", "option2"}, ShellCompDirectiveDefault
}
```

**Files to modify**: command.go, completions.go