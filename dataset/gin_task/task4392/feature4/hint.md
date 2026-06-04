Three small, coordinated changes across three files:

- `binding/binding.go`: declare a package-level `var EnableBindingTagSkip = false` (must default to `false`).
- `binding/form_mapping.go`: in the struct-field loop inside `mapping`, add a guard right before the unexported-field check — if `EnableBindingTagSkip` is true and the field's `binding` tag equals `"-"`, `continue`.
- `binding/default_validator.go`: in `ValidateStruct`, add a nil-pointer early return immediately after `value := reflect.ValueOf(obj)` — if `value.Kind() == reflect.Ptr && value.IsNil()`, return `nil`. Then, inside the slice loop, pull the element out, and if `EnableBindingTagSkip` is true and the element is a nil pointer, skip it with `continue` before passing it to the recursive call.

The nil-pointer early return applies unconditionally (regardless of `EnableBindingTagSkip`). The slice nil-element skip is gated on `EnableBindingTagSkip`.

Files: `binding/binding.go`, `binding/default_validator.go`, `binding/form_mapping.go`
