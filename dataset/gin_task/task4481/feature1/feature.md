**Title**: Replace hardcoded localhost IP strings with constants

The codebase currently uses hardcoded "127.0.0.1" and "::1" strings for loopback addresses in several places. These should be replaced with package-level constants to centralize the definitions and avoid "magic strings" across the package.

Two new constants should be introduced:
- `localhostIP`: representing the default IPv4 loopback address ("127.0.0.1").
- `localhostIPv6`: representing the default IPv6 loopback address ("::1").

All internal references to these hardcoded IP strings, including those within test files and utility functions, should be updated to use these new constants. This ensures consistency and simplifies future maintenance if the default loopback addresses ever change.

The constants must be declared at package level in `package gin` with exactly those names and string values, so that code in the same package can refer to them as `localhostIP` and `localhostIPv6`.