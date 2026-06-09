This is a straightforward Go 1.22 modernization — replace three-part integer `for` loops with `for i := range n` wherever the loop variable is only used as an index into a fixed-size range. Touch four loops across three files:

- `binding/default_validator.go`: two loops — `for i := 0; i < len(err); i++` in `SliceValidationError.Error()` and `for i := 0; i < count; i++` in `ValidateStruct`
- `binding/form_mapping.go`: one loop — `for i := 0; i < value.NumField(); i++` in `mapping`
- `utils.go`: one loop — `for i := 0; i < len(s); i++` in `isASCII`

The loop body stays identical in each case; only the loop header changes. No logic, no API shape, no behavior changes — pure syntax modernization.

Files: `binding/default_validator.go`, `binding/form_mapping.go`, `utils.go`
