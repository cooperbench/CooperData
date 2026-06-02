**Title**: Options should support a custom Getter function for environment lookups

Currently, the library resolves environment variables using the system environment or a provided `Environment` map. There is no way to inject a custom lookup strategy—such as fetching values from a remote secret manager or a specialized configuration store—at runtime.

The `Options` struct should include a new `Getter` field, which is a function with the signature `func(string) string`. 

When `Getter` is provided in `Options`:
- It should be used to look up values for keys defined in `env` tags.
- It should be used to resolve variables during expansion (e.g., when a value contains `${VAR}` and the `expand` option is active).
- It should take precedence over the `Environment` map within the `Options` struct.
- If the `Getter` returns an empty string for a key, the library should treat the value as missing and fall back to the `envDefault` value if one is defined.

```go
type Options struct {
    // ... existing fields ...

    // Getter if provided, the library should use this function to look up
    // environment variables instead of 'os.Getenv' or the 'Environment' map.
    Getter func(string) string
}
```

**Files to modify**: env.go