**Title**: Modernize integer for-loops using range over int

Go 1.22 introduced the ability to range over integers directly. Currently, several parts of the codebase use the more verbose three-part loop syntax for simple integer iteration.

The following pattern:
```go
for i := 0; i < count; i++ {
    // ...
}
```

Should be refactored to use the modern range syntax:
```go
for i := range count {
    // ...
}
```

This refactoring should be applied to loops iterating over slice lengths in validation error formatting, struct field counts during form mapping, and character indices in string utility functions. This change improves readability and aligns the codebase with modern Go idioms.

**Files to modify**: binding/default_validator.go, binding/form_mapping.go, utils.go