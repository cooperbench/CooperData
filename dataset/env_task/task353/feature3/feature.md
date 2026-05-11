**Title**: Case-insensitive environment variable lookups

Currently, environment variable lookups are strictly case-sensitive. On some systems or in specific configurations, it is desirable to match environment keys regardless of their casing.

The `Options` struct should include a new boolean field `CaseInsensitive`. When this option is set to `true`:

*   Lookups for environment variables defined in `env` tags should match keys in the environment (or the provided `Environment` map) case-insensitively.
*   Variable expansion (e.g., using the `expand` tag option or `${VAR}` syntax) should resolve references case-insensitively.
*   If a custom `Environment` map is provided in `Options`, its keys should be treated case-insensitively during merging and lookups.
*   Internal tracking of resolved variables (used for cross-field expansion) should be case-insensitive.

When `CaseInsensitive` is `false` (the default), the existing case-sensitive behavior must be preserved.

```go
type Config struct {
    Foo string `env:"foo"`
    Bar string `env:"BAR,expand"`
}

// With CaseInsensitive: true
// If OS environment has FOO=value1 and bar=${foo}
// Config.Foo becomes "value1"
// Config.Bar becomes "value1"
```

**Files to modify**: env.go