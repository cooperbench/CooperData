**Title**: Support trusting proxies via a custom header and value

Currently, Gin's `ClientIP()` method determines whether to trust headers like `X-Forwarded-For` based solely on whether the remote IP address matches the network origins defined in `SetTrustedProxies()`. In some infrastructure setups, it is more reliable or necessary to verify a proxy's identity using a shared secret or token passed in a specific request header.

The `Engine` struct should be updated to include two new configuration fields: `TrustedProxyHeader` and `TrustedProxyValue`.

When `TrustedProxyHeader` is configured, `ClientIP()` should consider a request as coming from a trusted proxy if the incoming request contains that header with a value exactly matching `TrustedProxyValue`. This check should be additive to the existing IP-based trust logic; a request is trusted if its source IP is trusted OR if it provides the valid proxy header/value pair.

If a request is deemed trusted via this header mechanism, and `ForwardedByClientIP` is enabled, `ClientIP()` should parse the client IP from the headers defined in `RemoteIPHeaders` (e.g., `X-Forwarded-For`). If the header is not set or the value is incorrect, and the source IP is not in the trusted proxy list, the method should fall back to returning the immediate `RemoteAddr`.

**Files to modify**: context.go, gin.go