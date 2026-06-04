Add a `TrustedProxyCheck func(ip string) bool` field to the `Engine` struct in `gin.go`. Then in two places, treat an IP as trusted if either the existing CIDR check passes OR `TrustedProxyCheck` is non-nil and returns true for that IP's string representation:

- In `isTrustedProxy` (gin.go): short-circuit to `true` at the top of the function when `TrustedProxyCheck` matches, before the `trustedCIDRs` nil-check.
- In `ClientIP` (context.go): extend the `trusted` assignment so it also ORs in the `TrustedProxyCheck` result, which lets multi-hop header walking work for dynamically-trusted proxies.

The check in `ClientIP` must apply to the immediate `RemoteAddr` IP so that intermediate hops trusted via `TrustedProxyCheck` allow the `X-Forwarded-For` chain to be walked all the way back to the original client.

Files: `gin.go`, `context.go`
