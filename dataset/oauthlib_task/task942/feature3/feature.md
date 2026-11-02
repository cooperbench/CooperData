**Title**: Request parameter parsing should support list-type parameters and a registry for defaults

The `Request` class currently handles OAuth and OpenID Connect parameters by parsing the URI query and request body into a flat dictionary. This approach has two limitations: it doesn't support parameters that should be collected into lists when multiple occurrences are present, and it requires hardcoding `None` defaults for a specific set of keys in the constructor.

The `Request` class should utilize a parameter mapping to define recognized parameters and their expected types (either "single" or "list"). 

- **Single parameters**: If the parameter is provided multiple times in the request (e.g., in both the query string and the body, or repeated in the query), the last value encountered should be used. These should default to `None`.
- **List parameters**: All occurrences of the parameter should be collected into a list in the order they appear. These should default to an empty list `[]`.

Occurrences in the query string are considered to come before occurrences in the request body, so for a single parameter present in both the body value wins, and for a list parameter the query string values are listed first.

The following parameters should be recognized:
1. All existing OAuth/OIDC parameters (such as `client_id`, `scope`, `nonce`, `prompt`, etc.) should be treated as "single" types.
2. A new `tenant` parameter should be treated as a "single" type.
3. A new `tags` parameter should be treated as a "list" type.

Parameters encountered in the request that are not explicitly defined in the mapping should continue to be handled as "single" types (where the last value wins) to maintain compatibility with arbitrary request data.

```python
# Example behavior for the new parameters:
# URI: ?tenant=t1&tenant=t2
request.tenant  # should be "t2"

# URI: ?tags=tag1&tags=tag2
request.tags    # should be ["tag1", "tag2"]

# URI: ?tags=tag1
request.tags    # should be ["tag1"]

# URI: (no tags present)
request.tags    # should be []
```

**Files to modify**: oauthlib/common.py