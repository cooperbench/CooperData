In `ClientIP()` in `context.go`, the current flow immediately calls `net.ParseIP(c.RemoteIP())` and returns `""` on failure, then checks `isTrustedProxy`. You need to split this into two paths: first check whether the connection came in over a Unix socket, and if so mark it trusted without touching `remoteIP`; only fall back to the existing CIDR-based proxy check when that Unix check doesn't apply.

Concretely, pull the `http.LocalAddrContextKey` value from `c.Request.Context()` and assert it to `net.Addr`. If the network name has the prefix `"unix"`, set a `trusted` flag and skip the `remoteIP` parse entirely. Otherwise, run the original `net.ParseIP` / `isTrustedProxy` logic as the fallback. The rest of the function (looping over `RemoteIPHeaders` when `trusted && ForwardedByClientIP`) stays unchanged.

File: `context.go`
