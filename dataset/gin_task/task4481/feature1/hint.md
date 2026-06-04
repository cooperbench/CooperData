Add two package-level constants near the existing `BindKey` constant in `utils.go`: `localhostIP = "127.0.0.1"` and `localhostIPv6 = "::1"`. Then replace the hardcoded string literals in the test files: use `localhostIPv6` for the `[::1]` remote address in `context_test.go`, and use `localhostIP` in both the `http.Get` URL in `context_test.go` and the `net.Listen` address in `gin_test.go`.

Files: `utils.go`, `context_test.go`, `gin_test.go`
