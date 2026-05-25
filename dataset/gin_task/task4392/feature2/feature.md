**Title**: Support standalone `default` tag in form binding

Currently, default values for form binding are only supported when defined inline within the `form` tag (e.g., `form:"name,default=guest"`). The binder should be updated to support a standalone `default` tag on struct fields.

When a field is missing from the form data, the binder should look for a default value using the following priority:
1. The `default` key within the `form` tag (legacy behavior).
2. The value of a standalone `default` tag on the struct field.

If a default value is found (from either source) and the target field is a slice or an array, semicolon-separated values (e.g., `default:"red;blue;green"`) should be converted to comma-separated values to ensure they are processed correctly by the underlying collection parsers. This conversion should occur if the `collection_format` tag is empty, `"multi"`, or `"csv"`.

This behavior should apply to all supported types, including basic types, slices, and nested structs.

```go
type User struct {
    // Should use "guest" if "name" is missing
    Name string `form:"name" default:"guest"`
    
    // Should use "18" if "age" is missing
    Age int `form:"age" default:"18"`

    // Should use "form_default" because the form tag has priority
    Status string `form:"status,default=form_default" default:"tag_default"`

    // Should result in []string{"a", "b"}
    Tags []string `form:"tags" default:"a;b"`
}
```

**Files to modify**: binding/form_mapping.go