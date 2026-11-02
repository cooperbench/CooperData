**Title**: Add GetLocalIPs utility to retrieve non-loopback IP addresses

Gin currently lacks a built-in utility to programmatically determine the host's local IP addresses, which is often required for service discovery, registration, or diagnostic logging.

A new function `GetLocalIPs()` should be added to return a slice of strings containing all non-loopback IP addresses assigned to the machine's network interfaces. The function should filter out standard loopback addresses (specifically `127.0.0.1` and `::1`).

To support environments where only IPv4 connectivity is relevant, a global configuration variable `LocalIPsIPv4Only` should be introduced. It should be a boolean defaulting to `false`. When this flag is set to `true`, `GetLocalIPs()` should exclude any IPv6 addresses from the resulting list.

```go
// Example usage
ips, err := gin.GetLocalIPs()
// returns e.g., ["192.168.1.15", "fe80::1"], nil

gin.LocalIPsIPv4Only = true
ips, _ = gin.GetLocalIPs()
// returns e.g., ["192.168.1.15"], nil
```

The implementation should handle various network address types provided by the system and skip any entries that do not resolve to a valid IP address. Each returned entry should be the plain IP string (no mask or prefix suffix). If the underlying system call to retrieve interface addresses fails, `GetLocalIPs()` should return that error unchanged (not wrapped) together with a nil slice.

So that the address lookup can be substituted from inside the `gin` package (for example by the package's own tests), `GetLocalIPs()` must obtain the interface addresses through a reassignable package-level variable declared as `var interfaceAddrs = net.InterfaceAddrs` (of type `func() ([]net.Addr, error)`), rather than calling `net.InterfaceAddrs` directly.

**Files to modify**: utils.go