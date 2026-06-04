Add a `LastModified time.Time` field to the `Data` struct in `render/data.go`, then update the `Render` method to conditionally write the `Last-Modified` response header. The header must only be set when `LastModified` is not the zero value — use `IsZero()` to guard it. Format the time using `http.TimeFormat` (which produces RFC1123 GMT) via `r.LastModified.UTC().Format(http.TimeFormat)`, and write the header before calling `w.Write`. When `LastModified` is zero (omitted), the header must be absent from the response entirely.

File: `render/data.go`
