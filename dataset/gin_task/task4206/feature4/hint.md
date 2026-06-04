Add a `StatusCode int` field to the `Data` struct in `render/data.go`, then update `Render` to call `w.WriteHeader(r.StatusCode)` before `w.Write` — but only when `StatusCode > 0`. A zero or negative value must leave the status code untouched (defaulting to 200); the guard must be strictly `> 0`, not `!= 0`.

File: `render/data.go`
