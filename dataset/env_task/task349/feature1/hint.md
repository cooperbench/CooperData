Four related changes all live in `env.go`:

- **`getRawEnv`**: apply `os.Expand(val, opts.getRawEnv)` to the returned value so that `$VAR`/`${VAR}` references inside `Environment` map entries and `envDefault` values are resolved recursively. The current code returns the raw string without expansion.
- **`customOptions`**: replace the hand-written field-by-field nil-check merge with a reflection-based `mergeOptions` helper. The key semantic difference is that map fields (e.g. `FuncMap`) should be merged entry-by-entry (source keys written into the target map) rather than the whole map being replaced. Non-zero scalar fields from the caller's `Options` should overwrite the defaults.
- **`isSliceOfStructs`**: drop the `opts Options` parameter (update the call site in `doParseField` too). Rewrite the body to explicitly handle two shapes: `*[]struct` (pointer-to-slice) and `[]struct` (direct slice). The old logic that checked `defaultBuiltInParsers`, `FuncMap`, and `TextUnmarshaler` should be removed entirely — only check kinds.
- **`Options` struct**: add `PrefixTagName` and `DefaultValueTagName` string fields if they aren't already present, and ensure `defaultOptions()` populates them with `"envPrefix"` and `"envDefault"` respectively.
- The public function `ParseAsithOptions` should be renamed to `ParseAsWithOptions` (typo fix) everywhere it appears.

Files: `env.go`, `README.md`
