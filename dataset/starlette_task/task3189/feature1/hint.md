Add a `_wrap_websocket_denial_send` helper method to the `Response` base class. It takes a `send: Send` callable and returns a wrapped version that rewrites any `http.response.start` or `http.response.body` message type to its `websocket.*` prefixed counterpart before forwarding. Import `Message` from `starlette.types` at the top of the file.

- In `Response.__call__`, check `scope["type"] == "websocket"` and, if true, wrap `send` before sending the two messages (instead of the current prefix-string approach).
- In `StreamingResponse.__call__`, add an early-return branch for `scope["type"] == "websocket"`: wrap `send`, call `self.stream_response(send)`, run `self.background` if set, then return — skipping all the ASGI spec-version / pathsend logic entirely.
- In `FileResponse.__call__`, compute `scope_type = scope["type"]` first, then gate both `send_header_only` and `send_pathsend` on `scope_type == "http"` (so neither key is accessed when the scope is a websocket), and wrap `send` when `scope_type == "websocket"`.

The `StreamingResponse` websocket path must emit exactly three messages: `websocket.http.response.start`, one `websocket.http.response.body` per chunk, and a final `websocket.http.response.body` with `more_body=False`.

File: `starlette/responses.py`
