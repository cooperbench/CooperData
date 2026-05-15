**Title**: Recursive environment variable expansion

When using the `expand` option in an `env` tag, environment variables should be resolved recursively. Currently, variables are expanded against the environment, but if the resulting value contains further variable references (e.g., `${VAR}`), those nested references are not resolved.

The expansion logic should be updated so that if a variable `A` references `B`, and `B` references `C`, requesting `A` with expansion returns the fully resolved string. This recursive resolution should apply to both values retrieved from the environment and default values provided via the `envDefault` tag.

```go
type Config struct {
    Var string `env:"C,expand"`
}

// Given environment:
// A="foo"
// B="${A}bar"
// C="${B}baz"

// Parsing should result in Config.Var == "foobarbaz"
```

This should also work when a default value contains a reference to an environment variable that itself requires expansion.

**Files to modify**: env.go