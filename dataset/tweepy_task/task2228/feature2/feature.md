**Title**: Expose rate limit headers and JSON response in HTTPException

`HTTPException` and its subclasses (such as `TooManyRequests` or `NotFound`) currently parse error codes and messages from the Twitter API but do not provide direct access to rate limit metadata or the full JSON response body.

`HTTPException` should be updated to include the following new public attributes:
- `response_json`: The parsed JSON response body (as a `dict`), if available.
- `rate_limit_limit`: The value of the `x-rate-limit-limit` header as an `int`.
- `rate_limit_remaining`: The value of the `x-rate-limit-remaining` header as an `int`.
- `rate_limit_reset`: The value of the `x-rate-limit-reset` header as an `int`.

The constructor for `HTTPException` should accept an optional `response_json` keyword argument. Upon initialization, the exception should attempt to extract the rate limit values from the response headers. If a header is missing or contains a value that cannot be converted to an integer, the corresponding attribute should be `None`.

The request handling logic in `API`, `Client`, and `AsyncClient` should be updated to ensure that when an `HTTPException` (or subclass) is raised, the `response_json` is passed if it has already been parsed, and that the exception has access to the response headers to populate the rate limit attributes.

```python
try:
    client.get_user(username="Twitter")
except tweepy.TooManyRequests as e:
    print(f"Limit: {e.rate_limit_limit}")
    print(f"Remaining: {e.rate_limit_remaining}")
    print(f"Reset Timestamp: {e.rate_limit_reset}")
    print(f"Full JSON: {e.response_json}")
```

**Files to modify**: tweepy/api.py, tweepy/asynchronous/client.py, tweepy/client.py, tweepy/errors.py