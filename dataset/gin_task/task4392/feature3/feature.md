**Title**: Form binding should support optional fallback to json tags

Currently, the form binding process only recognizes fields annotated with the `form` tag. In many cases, structs used for API requests use identical names for both JSON and Form fields, requiring redundant tagging like `` `form:"user_id" json:"user_id"` ``.

A new global configuration variable `EnableFormTagFallback` should be added to the `binding` package. It should default to `false` to preserve existing behavior.

When `EnableFormTagFallback` is set to `true`, the form mapping logic should behave as follows:
- If a struct field has a `form` tag, that tag is used (standard behavior).
- If a struct field lacks a `form` tag but possesses a `json` tag, the `json` tag's value should be used as the key for form mapping.
- If both tags are present, the `form` tag takes precedence.
- If neither tag is present, or if the fallback is disabled, the field is handled according to existing rules (usually mapping by field name or ignoring if unexported).

This fallback should apply throughout the recursive mapping of nested structs.

The fallback is limited to form binding (the `form` tag). Binding driven by any other tag, such as URI binding (`uri`), is unaffected by `EnableFormTagFallback` and keeps using its own tag or the field name, so a field carrying only a `json` tag stays unbound there.

**Files to modify**: binding/form_mapping.go