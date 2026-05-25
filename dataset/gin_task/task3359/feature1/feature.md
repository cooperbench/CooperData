**Title**: ClientIP() should trust proxy headers for Unix socket connections

Currently, `ClientIP()` only processes headers like `X-Forwarded-For` if the remote address is identified as a trusted proxy via the engine's trusted proxies configuration. This creates friction when the application is behind a local proxy (like Nginx) communicating via a Unix domain socket, as there is no standard IP address to validate against the CIDR-based trusted list.

`ClientIP()` should be updated to automatically trust the connection if it originates from a Unix socket. It should check the request context for the local address (using `http.LocalAddrContextKey`); if the address network is identified as "unix", the connection should be considered trusted. 

When a connection is trusted via this Unix socket check, `ClientIP()` should proceed to parse the configured `RemoteIPHeaders` just as it would for a trusted IP address. This ensures that the correct client IP is resolved in socket-based deployments without requiring manual workarounds in the trusted proxies configuration.

**Files to modify**: context.go