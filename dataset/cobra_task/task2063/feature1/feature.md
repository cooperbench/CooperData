**Title**: Standardize flag completion retrieval API

The API for retrieving registered flag completion functions is currently inconsistent and incomplete. There is a global `GetFlagCompletion` function and a `Command.GetFlagCompletionByName` method, but the latter only searches local flags, meaning it fails to retrieve completion functions for inherited persistent flags.

A new method `GetFlagCompletionFunc(flagName string)` should be added to the `Command` struct to provide a unified way to access these functions. This method should return the completion function—which has the signature `func(*Command, []string, string) ([]string, ShellCompDirective)`—and a boolean indicating whether a function was found. 

Crucially, `GetFlagCompletionFunc` should resolve both local and persistent flags (including those defined on parent commands). The existing global `GetFlagCompletion` function and the `Command.GetFlagCompletionByName` method should be removed in favor of this new API.

```go
// Example usage:
// fn, ok := cmd.GetFlagCompletionFunc("my-persistent-flag")
```

**Files to modify**: completions.go