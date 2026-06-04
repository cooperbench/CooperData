Add a `reset_time` keyword-only argument to `TooManyRequests.__init__` in `tweepy/errors.py` — call `super().__init__(response, response_json=response_json)` and store `self.reset_time = reset_time`. Default it to `None`.

In all three request dispatchers, extract the header before deciding whether to wait or raise: set `reset_time = None`, then `if "x-rate-limit-reset" in response.headers: reset_time = int(response.headers["x-rate-limit-reset"])`. The sleep logic inside the `wait_on_rate_limit` branch must be guarded with `if reset_time is not None` (skip sleeping entirely when the header is absent). Pass `reset_time=reset_time` when constructing the `TooManyRequests` exception in each raise site. The `api.py` path already has `reset_time` computed before the 429 check — just pass it through.

- `reset_time` must be `None` (not raise, not 0) when the `x-rate-limit-reset` header is absent.
- `TooManyRequests(response)` with no keyword args must still work (backward compatibility).
- `reset_time` is stored as-is — no forced int conversion on the exception side; the int cast lives in the dispatcher.

Files: `tweepy/errors.py`, `tweepy/client.py`, `tweepy/asynchronous/client.py`, `tweepy/api.py`
