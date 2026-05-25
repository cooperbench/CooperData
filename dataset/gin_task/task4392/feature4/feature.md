**Title**: Support skipping field mapping with binding:"-" and improved nil pointer validation

The `binding` package should provide a way to explicitly skip field mapping and handle nil pointers during validation more gracefully. 

A new global boolean `EnableBindingTagSkip` should be added to the `binding` package, defaulting to `false`. When this is set to `true`, the mapping logic should ignore any struct field tagged with `binding:"-"`. This allows fields to have mapping tags (like `form` or `json`) for other purposes while being excluded from the binding process.

The default validator's `ValidateStruct` method should also be updated to handle nil values:
1. It should return `nil` immediately if the value passed to it is a nil pointer.
2. When validating slices and `EnableBindingTagSkip` is `true`, it should skip any elements that are nil pointers rather than attempting to validate them.

```go
type User struct {
    // This field should be ignored by the binder when EnableBindingTagSkip is true
    InternalCode string `form:"code" binding:"-"`
}

// Validation behavior:
// v.ValidateStruct((*User)(nil)) -> returns nil
// v.ValidateStruct([]*User{nil}) -> skips the nil element if EnableBindingTagSkip is true
```

**Files to modify**: binding/binding.go, binding/default_validator.go, binding/form_mapping.go