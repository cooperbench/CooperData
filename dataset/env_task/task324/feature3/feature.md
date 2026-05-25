**Title**: Configurable tag names and environment value trimming

The library currently uses hardcoded tag names for metadata: `envPrefix` for nested structs, `envSeparator` for slices and maps, and `envKeyValSeparator` for maps. These should be configurable via the `Options` struct to allow users to avoid collisions with other libraries or follow different naming conventions.

The `Options` struct should include three new string fields: `PrefixTagName`, `SeparatorTagName`, and `KeyValSeparatorTagName`. When these are provided in `ParseWithOptions`, the library should look for those custom tags on struct fields instead of the defaults. If they are omitted, they should default to `"envPrefix"`, `"envSeparator"`, and `"envKeyValSeparator"` respectively.

Additionally, a new `trim` option should be supported within the primary environment tag (e.g., the tag defined by `TagName`, which defaults to `env`). When `trim` is present, the value retrieved from the environment should have leading and trailing whitespace removed before being parsed into the target field.

```go
type Config struct {
    // Uses custom separator tag and trims whitespace from the raw env value
    Servers []string `env:"SERVERS,trim" sep:";"`
    
    // Uses custom prefix tag for nested struct
    Database struct {
        Host string `env:"HOST"`
    } `pfx:"DB_"`
}

opts := env.Options{
    SeparatorTagName: "sep",
    PrefixTagName:    "pfx",
}
env.ParseWithOptions(&cfg, opts)
```

**Files to modify**: env.go