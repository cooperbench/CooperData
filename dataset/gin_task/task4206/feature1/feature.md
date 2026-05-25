**Title**: Data.Render should explicitly set the Content-Length header

Currently, `render.Data.Render` writes the `Content-Type` and the raw bytes to the `http.ResponseWriter`, but it does not set the `Content-Length` header. While Go's standard library automatically sets this header for small payloads, it may omit it or use chunked encoding for larger data.

`Data.Render` should explicitly set the `Content-Length` header using the size of the provided data slice before writing the body. This ensures that clients receive the correct content length regardless of the payload size. If the data slice is empty, the header should not be set.

```go
data := render.Data{
    ContentType: "application/octet-stream",
    Data:        []byte("example"),
}
// Calling data.Render(w) should result in Content-Length: 7 being set in the response headers
```

**Files to modify**: render/data.go