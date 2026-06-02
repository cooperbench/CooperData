**Title**: Data renderer should support custom HTTP status codes

Currently, the `Data` struct in the `render` package only allows specifying the `ContentType` and the raw `[]byte` payload. There is no mechanism to provide a specific HTTP status code (e.g., 201 Created) directly through the `Data` instance; the `Render` method simply writes the content type and the body.

The `Data` struct should be updated to include a `StatusCode` integer field. When the `Render` method is called, it should check if a status code has been provided (i.e., it is greater than 0). If a status code is present, it should be written to the `http.ResponseWriter` before the data is written. If the field is unset or 0, the previous behavior should be preserved, allowing the underlying response writer to use its default status code (typically 200 OK) upon the first write.

```go
// Example usage
render.Data{
    ContentType: "text/plain",
    Data:        []byte("created"),
    StatusCode:  http.StatusCreated,
}.Render(w)
```

**Files to modify**: render/data.go