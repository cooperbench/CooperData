**Title**: StreamingResponse should support ETags and conditional requests

`StreamingResponse` currently does not provide a built-in mechanism for ETag validation. Users must manually check request headers and return 304 responses to avoid streaming content when a client already has a cached version.

`StreamingResponse` should accept an optional `etag` string parameter in its constructor. 

- **Normalization**: If the provided `etag` does not already start with a weak identifier (`W/`) or double quotes (`"`), it should be automatically wrapped in double quotes when set in the response headers.
- **Conditional Requests**: When the response is executed, it should inspect the `If-None-Match` header in the request scope. If this header matches the response's `etag`, the response should return a `304 Not Modified` status with an empty body instead of iterating through the content.
- **Background Tasks**: If a `background` task is provided to the `StreamingResponse`, it should still be executed even if the response results in a `304 Not Modified`.

```python
# Usage example
async def content():
    yield b"data"

# If request header 'If-None-Match' is '"123"', 
# this returns 304 with no body.
response = StreamingResponse(content(), etag="123")
```

**Files to modify**: starlette/responses.py