Add a class-level `_PARAM_MAP` dict to the `Request` class (in `oauthlib/common.py`) that maps each recognized parameter name to either `"single"` or `"list"`. All existing OAuth/OIDC parameters plus a new `tenant` key should be `"single"`; a new `tags` key should be `"list"`.

In `__init__`, replace the hardcoded `self._params = { ... }` dict (and the two `update` calls that follow) with a loop that seeds defaults from `_PARAM_MAP` — `None` for single, `[]` for list — then iterate over `urldecode(self.uri_query) + (self.decoded_body or [])` in one pass: for list-type keys, append; for everything else (including unknown keys), overwrite so the last value wins.

Key requirements:
- `request.tags` must default to `[]` when the parameter is absent, and collect all occurrences in order when present.
- `request.tenant` (and all other single parameters) must default to `None`; when repeated, the last occurrence wins.
- `Request._PARAM_MAP` must be a class attribute (not instance) so it's accessible as `Request._PARAM_MAP`.

File: `oauthlib/common.py`
