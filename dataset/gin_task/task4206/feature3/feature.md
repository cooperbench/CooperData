**Title**: Data renderer should support Last-Modified header

The `Data` struct currently allows rendering raw bytes with a specific `ContentType`, but it lacks a way to communicate the modification time of the resource to the client. This prevents clients and proxies from effectively caching the response or using conditional requests.

The `Data` struct should include a new `LastModified` field of type `time.Time`. When the `Render` method is called, if `LastModified` is not the zero value, the `Last-Modified` header should be set on the response. The header value should be formatted according to the standard HTTP time format (RFC1123). If `LastModified` is not provided or is the zero value, the header should not be added to the response.

```go
// Example usage
r := render.Data{
    ContentType:  "application/octet-stream",
    Data:         []byte{0x00, 0x01},
    LastModified: time.Date(2023, 1, 1, 12, 0, 0, 0, time.UTC),
}
// Calling r.Render(w) should set Last-Modified: Sun, 01 Jan 2023 12:00:00 GMT
```

**Files to modify**: render/data.go