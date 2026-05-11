**Title**: Options.InheritEnv to allow selective system environment inheritance

Currently, when `Options.Environment` is provided to `ParseWithOptions`, it completely replaces the system environment. This makes it difficult to provide a few mock variables while still relying on specific real system variables (like `PATH` or `HOME`) without manually copying them into the map.

The `Options` struct should include a new `InheritEnv` field of type `[]string`. When `Environment` is explicitly provided, any keys listed in `InheritEnv` should be retrieved from the system environment and merged into the active environment used for parsing.

- If `Environment` is provided and `InheritEnv` contains keys, those specific keys are copied from the system environment into the environment map.
- If a key specified in `InheritEnv` does not exist in the system environment, it should be ignored (not added to the map).
- If `Environment` is not provided, the library continues to use the full system environment by default, and `InheritEnv` has no effect.

```go
type config struct {
    Home string `env:"HOME"`
    User string `env:"USER"`
    Port string `env:"PORT"`
}

// System has HOME=/home/user and USER=alice
opts := Options{
    Environment: map[string]string{"PORT": "8080"},
    InheritEnv:  []string{"HOME"},
}

// After ParseWithOptions:
// cfg.Home == "/home/user" (inherited)
// cfg.Port == "8080"      (from Environment map)
// cfg.User == ""          (not in Environment and not inherited)
```

**Files to modify**: env.go