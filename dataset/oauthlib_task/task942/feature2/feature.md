**Title**: Add audience parameter support to Request class

The `oauthlib.common.Request` class currently parses various OAuth2 parameters from the URI query string and request body (such as `scope`, `state`, and `redirect_uri`), but it does not explicitly handle the `audience` parameter. This parameter is commonly used in various OAuth2 and OpenID Connect flows to specify the intended recipient of a token.

The `Request` object should include `audience` in its set of recognized parameters. It should be extracted automatically from either the query string or the URL-encoded body during initialization. If the parameter is missing, the attribute should default to `None`. In cases where multiple `audience` values are provided in the request, the last one should be used, consistent with how other single-value parameters are handled in this class.

```python
from oauthlib.common import Request

# Should extract from query string
req = Request("https://example.com/token?audience=https%3A%2F%2Fapi.example.com")
# req.audience should be "https://api.example.com"

# Should extract from body
req = Request("https://example.com/token", http_method="POST", body="audience=my_aud")
# req.audience should be "my_aud"

# Should default to None
req = Request("https://example.com/token")
# req.audience should be None
```

**Files to modify**: oauthlib/common.py