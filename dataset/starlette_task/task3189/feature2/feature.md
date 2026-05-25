**Title**: StreamingResponse and FileResponse should handle Expect: 100-continue headers

Currently, when a client sends a request with the `Expect: 100-continue` header, Starlette's `StreamingResponse` and `FileResponse` do not send the required interim `100 Continue` response. This can cause clients to hang or time out while waiting for acknowledgement before sending the request body.

Both `StreamingResponse` and `FileResponse` should check the request headers in the ASGI scope when they are called. If the `Expect` header is present and its value is `100-continue`, the response should send an interim ASGI message before proceeding with the normal response lifecycle:

```python
# Interim message to be sent if Expect: 100-continue is present
await send({
    "type": "http.response.start",
    "status": 100,
    "headers": [],
})
```

This logic should only apply to `http` scope types where headers are available. The interim message must be sent via the `send` callable before the actual response (e.g., the 200 OK or 206 Partial Content) begins.

**Files to modify**: starlette/responses.py