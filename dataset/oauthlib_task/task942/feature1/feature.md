**Title**: Request object should support the resource parameter (RFC 8707)

The `oauthlib.common.Request` class currently tracks a specific set of standard OAuth parameters (such as `scope`, `redirect_uri`, and `response_type`) in its internal parameter mapping. However, it does not yet include the `resource` parameter defined in RFC 8707 (Resource Indicators for OAuth 2.0).

The `Request` class should be updated to include `resource` in its default parameters. When a request is initialized, the `resource` parameter should be automatically parsed from the URI query string or the request body and made accessible as an attribute on the `Request` instance. If the parameter is not provided in the request, it should default to `None`.

```python
# Example usage
from oauthlib.common import Request

# From query string
r = Request("https://example.com/token?resource=https%3A%2F%2Fapi.example.com")
assert r.resource == "https://api.example.com"

# From body
r = Request("https://example.com/token", http_method='POST', 
            body="grant_type=authorization_code&resource=https%3A%2F%2Fapi.example.com")
assert r.resource == "https://api.example.com"
```

**Files to modify**: oauthlib/common.py