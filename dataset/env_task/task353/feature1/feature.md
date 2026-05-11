**Title**: Options.Environment should overwrite system environment instead of merging

Currently, when providing a custom environment via `Options.Environment`, the map is merged with the default system environment. This causes "environment bleed" where system variables remain accessible even when an explicit environment is defined (e.g., for testing isolation).

`Options.Environment` should strictly define the environment keys and values accessible for the service. If this field is set in `Options`, the parser should use it exclusively. If it is set to an empty map, the parser should see no environment variables, regardless of the system state.

Note that `Options.FuncMap` should continue to merge with default functions; only `Environment` should switch to overwrite behavior.

```go
type Config struct {
    Foo string `env:"FOO"`
}

// If the system environment has FOO=101:
var cfg Config

// Providing an empty map should result in Foo being empty.
// Currently, it merges and Foo becomes "101".
opts := Options{Environment: map[string]string{}}
ParseWithOptions(&cfg, opts) 

// Providing a specific map should only use that map.
opts2 := Options{Environment: map[string]string{"BAR": "202"}}
ParseWithOptions(&cfg, opts2) // Foo should be ""
```

**Files to modify**: env.go