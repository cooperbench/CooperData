**Title**: WebSocket denial support for StreamingResponse and FileResponse

`Response` currently supports being returned within a WebSocket scope (typically to deny a connection with a specific status code) by prefixing ASGI message types with `websocket.`. However, `StreamingResponse` and `FileResponse` do not currently implement this logic, causing protocol errors if they are used to reject a WebSocket handshake.

All response types should detect if `scope["type"] == "websocket"`. When this is the case, any ASGI messages of type `http.response.start` or `http.response.body` sent via the `send` callable must be renamed to `websocket.http.response.start` and `websocket.http.response.body` respectively.

Specific requirements for subclasses:
- **StreamingResponse**: When used in a WebSocket scope, it should correctly stream its content using the prefixed message types and ensure that any associated `background` task is executed after the stream completes. In a WebSocket scope it must never await the `receive` callable — there is no client disconnect to listen for — whatever ASGI spec version the scope advertises.
- **FileResponse**: When used in a WebSocket scope, it should use the prefixed message types. Additionally, it should bypass logic that relies on HTTP-specific scope keys (like `scope["method"]`) or HTTP-specific extensions (like `http.response.pathsend`), as these are not guaranteed to exist in a WebSocket scope.

**Files to modify**: starlette/responses.py