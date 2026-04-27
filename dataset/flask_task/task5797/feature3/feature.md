**Title**: Support labeled request contexts in FlaskClient

When using `FlaskClient` in a `with` block, request contexts are preserved. However, accessing these contexts can be difficult when multiple requests or redirects occur. This change introduces the ability to label contexts for easy retrieval.

`FlaskClient.open` (and all methods that call it, like `get`, `post`, etc.) now accepts an optional `context_label` string. When provided, the request context for that call is stored and can be retrieved using the new `client.get_context(label)` method.

- `FlaskClient.get_context(label: str)`: Returns the preserved context associated with the given label. Raises `KeyError` if the label is not found.
- `FlaskClient.preserve_context_labels`: A boolean attribute (defaults to `True`) that controls whether labels are tracked.
- Labels are only valid for the duration of the current `open()` call. Each new call to `open()` clears any labels stored from previous requests.
- Labels are also cleared when the client's context manager exits.
- In the case of redirects with `follow_redirects=True`, the label is applied to the contexts in the redirect chain. If multiple contexts are preserved in one chain with the same label, the last one wins.

```python
with client:
    client.get("/page1", context_label="first")
    ctx = client.get_context("first")
    assert ctx.request.path == "/page1"

    # The next request clears previous labels
    client.get("/page2", context_label="second")
    ctx2 = client.get_context("second")
    # client.get_context("first") would now raise KeyError
```

**Files to modify**: src/flask/testing.py