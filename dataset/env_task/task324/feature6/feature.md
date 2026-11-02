**Title**: Add `trim` option to `env` struct tags

Environment variables can sometimes contain accidental leading or trailing whitespace. Currently, the library parses these values exactly as they are defined in the environment, which can lead to configuration errors.

The `env` struct tag should support a new `trim` option. When this option is enabled for a field, the value retrieved from the environment should have all leading and trailing whitespace removed (matching the behavior of `strings.TrimSpace`). 

If the `expand` option is used in conjunction with `trim`, the trimming should be performed on the resulting string after environment variable expansion has occurred. Trimming applies to whichever value the field ends up with, including one coming from `envDefault`: a field tagged `env:"MISSING,trim" envDefault:"  default  "` resolves to `"default"` when `MISSING` is unset. By default, if the `trim` option is not specified, the value should remain untrimmed to preserve backward compatibility.

```go
type Config struct {
    // If API_KEY="  secret_value  ", Key will be "secret_value"
    Key string `env:"API_KEY,trim"`

    // If ADDR="  ${HOST}  " and HOST="localhost", Address will be "localhost"
    Address string `env:"ADDR,expand,trim"`

    // Existing behavior: if NAME="  untrimmed  ", Name will be "  untrimmed  "
    Name string `env:"NAME"`
}
```

**Files to modify**: env.go