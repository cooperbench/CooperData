Add two exported functions near the top of `utils.go`, right before the existing `Bind` function. `GetLoopbackAddresses()` should start with the hardcoded slice `["127.0.0.1", "::1"]`, then check `os.Getenv("GIN_LOOPBACK_ADDRESSES")` and if non-empty, split on `","` and append to the slice. `IsLoopback(address string) bool` should delegate to `GetLoopbackAddresses()` and return `false` for empty string input (the empty-string guard is needed even if `""` is somehow in the list). Make sure `os` and `strings` are imported — they likely already are, but double-check.

File: `utils.go`
