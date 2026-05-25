**Title**: Data renderer should support custom HTTP headers

The `Data` struct currently only supports setting a `ContentType` and the raw `Data` payload. There is no built-in way to include additional HTTP headers when rendering raw bytes using this struct.

The `Data` struct should be updated to include a `Headers` field of type `http.Header`. When the `Render` method is executed, it should apply any headers defined in this field to the `http.ResponseWriter` before writing the response body. This must support standard header behavior, including multiple values for a single key.

```go
// Example usage
data := render.Data{
    ContentType: "image/png",
    Data:        []byte("..."),
    Headers: http.Header{
        "X-Custom-Header": []string{"value"},
        "X-Multi":         []string{"v1", "v2"},
    },
}
```

**Files to modify**: render/data.go