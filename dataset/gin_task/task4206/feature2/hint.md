Add a `Headers http.Header` field to the `Data` struct in `render/data.go`. In the `Render` method, after calling `WriteContentType`, iterate over the new `Headers` map and assign each key's slice of values directly into `w.Header()` — this preserves multi-value headers (e.g. `w.Header()[k] = v` rather than calling `Add`/`Set` in a loop). The header writes must happen before `w.Write` is called.

File: `render/data.go`
