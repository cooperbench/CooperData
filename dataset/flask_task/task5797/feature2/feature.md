**Title**: Control context preservation in FlaskClient

By default, `FlaskClient` clears any preserved request or application contexts before each new request to prevent state leakage across multiple calls or redirects within a `with client:` block. This behavior can now be configured.

`FlaskClient` gains a `keep_preserved_contexts` attribute, which defaults to `False`. When set to `True`, the client will not automatically clear the context stack before initiating a new request. This allows for testing scenarios where state needs to persist or be inspected across multiple sequential requests.

A new public method `clear_preserved_contexts()` is added to `FlaskClient` to allow manual clearing of the internal context stack. This method is called automatically when entering or exiting the client's context manager, and is called before each request only if `keep_preserved_contexts` is `False`.

```python
with app.test_client() as client:
    client.keep_preserved_contexts = True
    client.get("/first")
    # request context for /first is still available
    client.get("/second") 
    # request context for /first was NOT cleared before /second started
    client.clear_preserved_contexts()
    # now all contexts are cleared
```

**Files to modify**: src/flask/testing.py