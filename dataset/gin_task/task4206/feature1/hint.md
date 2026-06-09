In `render/data.go`, add a `Content-Length` header inside the existing `Render` method, right before the `w.Write` call. Use `strconv.Itoa(len(r.Data))` and set it via `w.Header().Set(...)` — but only when the data slice is non-empty (skip the header entirely when length is 0). You'll need to add `"strconv"` to the import block. The header must be set before the body is written, and the existing `TestRenderData` assertion expects `"19"` as the `Content-Length` for the `"#!PNG some raw data"` payload.

File: `render/data.go`
