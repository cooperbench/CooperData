The main change lives in `tweepy/errors.py`: update `HTTPException.__init__` to accept an optional keyword argument `headers`. When `headers` is `None`, fall back to `response.headers` (wrapped in a try/except for `AttributeError` so aiohttp-style response objects without `status_code` still work). Then set `self.retry_after` by calling `int(headers.get("Retry-After"))`, catching both `TypeError` (header missing / `None`) and `ValueError` (non-integer string) to fall back to `None`.

The three call sites — `tweepy/api.py`, `tweepy/client.py`, and `tweepy/asynchronous/client.py` — each raise `HTTPException` and its subclasses; update every raise to pass `headers=resp.headers` (or `headers=response.headers`). In `client.py` and `asynchronous/client.py` the 429 path has a `wait_on_rate_limit` branch — the `TooManyRequests` raise is inside the `else` block, so capture `headers = response.headers` before the branch and pass it in there.

Key requirements: `retry_after` must be an `int` when the header holds a valid integer string, and `None` for a missing header or a non-integer value like `"abc"`. The `headers` kwarg must override the response's own headers when explicitly supplied.

Files: `tweepy/errors.py`, `tweepy/api.py`, `tweepy/client.py`, `tweepy/asynchronous/client.py`
