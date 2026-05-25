**Title**: HTTPException should expose retry_after from response headers

Currently, when the Twitter API returns a rate limit error or a server-side retry hint, the `Retry-After` header is present in the response but is not easily accessible on the raised exception. Users must manually inspect `exception.response.headers`.

`HTTPException` and all its subclasses (including `TooManyRequests`, `TwitterServerError`, `BadRequest`, etc.) should include a new public attribute `retry_after`. 

- `retry_after` should be an `int` if the `Retry-After` header is present in the response and contains a valid integer.
- `retry_after` should be `None` if the header is missing or contains a non-integer value.

To support this, the `HTTPException` constructor should accept an optional `headers` keyword argument. When initializing, the exception should look for the "Retry-After" key in the provided `headers` mapping. If `headers` is not explicitly provided, it should attempt to extract them from the `response` object.

All locations in the library that raise `HTTPException` or its subclasses—specifically within the synchronous `API`, the version 2 `Client`, and the `AsyncClient`—should be updated to pass the response headers into the exception constructor to ensure this data is captured.

```python
# Example usage
try:
    client.get_tweet(id)
except TooManyRequests as e:
    if e.retry_after:
        time.sleep(e.retry_after)
```

**Files to modify**: tweepy/api.py, tweepy/asynchronous/client.py, tweepy/client.py, tweepy/errors.py