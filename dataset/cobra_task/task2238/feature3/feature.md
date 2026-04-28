**Title**: Add option to disable default completions for commands and their children

Cobra currently provides default completions (such as subcommands and flags) automatically. There is no built-in mechanism to suppress these default suggestions if a developer wants to provide a completely custom completion experience or silence completions for a specific branch of the command tree.

`CompletionOptions` should include a new boolean field `DisableDefaultCompletion` and a corresponding setter method `SetDisableDefaultCompletion(bool)`. 

When this option is set to `true` on a command, or is set to `true` on any of its parent commands, the completion engine should return an empty list of completions and the `ShellCompDirectiveNoFileComp` directive. This ensures that the suppression is inherited down the command hierarchy. If a parent has it disabled, all children are affected; if only a child has it disabled, the parent's own completions (like suggesting that child) remain active, but completions attempted while "inside" that child command are suppressed.

```go
// Example usage
rootCmd.CompletionOptions.DisableDefaultCompletion = true

// Or via setter
cmd.CompletionOptions.SetDisableDefaultCompletion(true)
```

**Files to modify**: completions.go