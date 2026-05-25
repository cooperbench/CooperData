**Title**: Add loopback address detection and configuration

The framework currently lacks a standard utility to identify loopback addresses, which is necessary for networking logic and security checks. 

`IsLoopback(address string) bool` should be implemented to report whether a given string is a recognized loopback address. It should return `false` if the address is an empty string.

`GetLoopbackAddresses() []string` should be implemented to return the full list of addresses recognized as loopback. This list should include the hardcoded defaults `"127.0.0.1"` and `"::1"`. 

The list of recognized addresses should be extensible via the environment variable `GIN_LOOPBACK_ADDRESSES`. If this variable is present, its value should be parsed as a comma-separated list of strings and appended to the default loopback addresses.

```go
// Default behavior
IsLoopback("127.0.0.1") // true
IsLoopback("::1")       // true
IsLoopback("8.8.8.8")   // false

// If GIN_LOOPBACK_ADDRESSES="10.0.0.1,172.16.0.1" is set:
IsLoopback("10.0.0.1") // true
GetLoopbackAddresses() // ["127.0.0.1", "::1", "10.0.0.1", "172.16.0.1"]
```

**Files to modify**: utils.go