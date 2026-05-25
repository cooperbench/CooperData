**Title**: Add CompletionPostProcessor to allow modification of completion results

Currently, shell completion results (the list of strings and the `ShellCompDirective`) are returned directly to the shell once generated. There is no mechanism to programmatically intercept, filter, or modify these results globally or at a parent-command level.

`CompletionOptions` should support a `CompletionPostProcessor` function. This processor allows a developer to inspect and transform the completion slice and the shell directive before they are returned to the shell.

```go
// The processor signature
func(completions []string, directive ShellCompDirective) ([]string, ShellCompDirective)
```

The `CompletionOptions` struct should expose this processor and provide a `SetCompletionPostProcessor` method. 

When completions are generated for a command, the library should look for a defined `CompletionPostProcessor`. The lookup should be hierarchical:
1. Check the current command's `CompletionOptions`.
2. If not found, traverse up the parent command chain.
3. Apply only the first processor found in this search.

This allows a root command to define a global filter (e.g., to always strip certain prefixes or force a specific directive like `ShellCompDirectiveNoSpace`) while allowing subcommands to override that behavior with their own specific logic.

**Files to modify**: completions.go