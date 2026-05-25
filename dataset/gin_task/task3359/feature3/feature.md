**Title**: Support RFC 7239 Forwarded header in ClientIP()

Gin currently determines the client's IP address by checking `X-Forwarded-For` and `X-Real-IP` headers when a request originates from a trusted proxy. It should be updated to support the standard `Forwarded` header defined in RFC 7239.

The `Forwarded` header should be added to the default list of `RemoteIPHeaders` initialized in `gin.New()`, appearing before `X-Forwarded-For`. 

When `ClientIP()` processes headers, it should detect the `Forwarded` header (case-insensitively) and apply specific parsing logic distinct from the standard comma-separated list parsing used for other headers. The parsing logic for `Forwarded` should:

- Split the header value by commas to iterate through proxy hops.
- For each hop, identify the `for` parameter (e.g., `for=192.0.2.60`).
- Strip optional double quotes from the `for` value.
- Handle IPv6 addresses by removing square brackets and any trailing port (e.g., `"[2001:db8::1]:443"` becomes `2001:db8::1`).
- Handle IPv4 addresses by removing any trailing port.
- Ignore entries where the identifier is `unknown` or `obfuscated`.
- Traverse the hops from right to left (most recent to oldest). The first IP address encountered that is not a trusted proxy should be returned as the client IP.

If the `Forwarded` header is not present in the engine's `RemoteIPHeaders` configuration, it should be ignored even if present in the request.

**Files to modify**: context.go, gin.go