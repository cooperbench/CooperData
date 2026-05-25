**Title**: Support custom trusted proxy validation logic

Currently, Gin determines if a remote IP is a trusted proxy solely based on a static list of CIDRs or IP addresses configured via `SetTrustedProxies`. This is restrictive for environments where proxy IPs are dynamic, managed by external services, or require complex validation logic.

The `Engine` struct should support a new field `TrustedProxyCheck`, which is a function with the signature `func(ip string) bool`. 

When `TrustedProxyCheck` is defined, the engine should use it to determine if an IP address is trusted. An IP should be considered trusted if it either matches the existing CIDR-based allowlist or if `TrustedProxyCheck` returns `true`. 

This check must be integrated into the `ClientIP()` resolution logic. If the immediate `RemoteAddr` or intermediate IPs in headers like `X-Forwarded-For` are identified as trusted via this custom check, the engine should continue parsing the headers to find the original client IP.

```go
router := gin.Default()

// Example: Trust a specific dynamic IP
router.TrustedProxyCheck = func(ip string) bool {
    return ip == "15.15.15.15"
}
```

**Files to modify**: context.go, gin.go