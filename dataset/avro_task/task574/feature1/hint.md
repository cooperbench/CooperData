Three files need changes. In `gen/gen.go`: add a `genEnums bool` field to the `Generator` struct, a `typeenums []typeenum` slice alongside the existing `typedefs` slice, a `WithEnums(bool) OptsFunc` option function, and a `resolveEnum` method that appends a new `typeenum` (name + symbols) and returns the enum's `Name` as the Go type. In the `generate` switch, add a guard in the `*avro.EnumSchema` case so it calls `resolveEnum` when `genEnums` is true, otherwise falls through to `"string"`. Pass `Typeenums` into the template data struct in `Write`. Also add the `typeenum` struct and its constructor at the bottom of the file.

In `gen/output_template.tmpl`: add a range block over `.Typeenums` that emits `type <Name> string` followed by a `const (...)` block — each constant name is the enum name concatenated with the symbol, converted to PascalCase via the existing `upperCamel` template function, with the string value being the original symbol literal.

In `cmd/avrogen/main.go`: add an `EnumsGen bool` field to the `config` struct, register a `-enums` boolean flag for it, and pass `gen.WithEnums(cfg.EnumsGen)` into the options slice.

The golden output file `gen/testdata/golden_enum.go` shows the exact expected format: `type Cards string` then a `const` block with entries like `CardsSpades Cards = "SPADES"` (enum name + symbol in PascalCase, typed to the enum, value is the original symbol string).

Files: `gen/gen.go`, `gen/output_template.tmpl`, `cmd/avrogen/main.go`
