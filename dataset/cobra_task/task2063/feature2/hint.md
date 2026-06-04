Add a `flagCompletionPatterns []flagPatternCompletion` field to the `Command` struct in `command.go`, along with a `flagPatternCompletion` struct holding a `pattern string` and a completion func. Then in `completions.go`:

- Add `RegisterFlagCompletionPattern(pattern string, f ...) error` — validate the pattern using `filepath.Match(pattern, "")` and return the error if it's malformed, otherwise append to `c.flagCompletionPatterns`.
- Update `GetFlagCompletionByName` so that after the existing `GetFlagCompletion` lookup misses, it iterates `c.flagCompletionPatterns` in order and returns the first `filepath.Match` hit.
- In `getCompletions`, after the `flagCompletionFunctions` map lookup, if `completionFn` is still nil, walk `finalCmd.flagCompletionPatterns` the same way and break on the first match.

Specific registrations via `RegisterFlagCompletionFunc` must take precedence over patterns; patterns are checked in registration order and the first match wins. Don't forget to import `"path/filepath"`.

Files: `command.go`, `completions.go`
