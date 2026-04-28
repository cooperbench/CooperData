**Title**: DefaultShellCompDirective should be customizable and inherited

Currently, Cobra defaults to `ShellCompDirectiveDefault` (triggering shell filename completion) whenever a command or flag lacks a registered completion function. This requires developers to manually register `NoFileCompletions` for every command and flag if they want to disable default filename completion.

`CompletionOptions` should support a custom fallback via a new `DefaultShellCompDirective` field. A helper method `SetDefaultShellCompDirective(ShellCompDirective)` should be added to `CompletionOptions` to facilitate setting this value.

The fallback directive should be resolved recursively:
1. If a command or flag has no specific completion function, Cobra should check the command's `CompletionOptions` for a custom `DefaultShellCompDirective`.
2. If none is set, it should check the parent command, continuing up to the root.
3. The first custom directive found in this hierarchy is used.
4. If no custom directive is found anywhere in the hierarchy, the behavior remains the legacy `ShellCompDirectiveDefault`.

This allows a root command to change the default behavior for all subcommands and flags, while still allowing specific subcommands to override that default again for their own subtrees.

```go
// Disable file completion by default for the entire CLI
rootCmd.CompletionOptions.SetDefaultShellCompDirective(cobra.ShellCompDirectiveNoFileComp)

// Re-enable it for a specific subcommand and its children
fileCmd.CompletionOptions.SetDefaultShellCompDirective(cobra.ShellCompDirectiveDefault)
```

**Files to modify**: completions.go