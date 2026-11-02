**Title**: Support for generating Go enums from Avro enums

Currently, the `avrogen` tool and the `gen` package map Avro `enum` types directly to Go `string` types. This loses type safety and makes it difficult to discover valid symbols for a field.

The generator should be updated to optionally generate dedicated Go types and constants for Avro enums.

### CLI Changes
The `avrogen` command-line tool should accept a new boolean flag `-enums`. When provided, the generator will produce named types and constants for all enums encountered in the schema.

### API Changes
The `gen` package should include a new option function `WithEnums(bool)` to enable or disable this behavior programmatically.

### Generation Logic
When enum generation is enabled:
1.  Avro `enum` schemas should resolve to their defined `Name` in Go (e.g., a schema named `Cards` results in a Go type `Cards`) instead of the default `string`.
2.  The generator should produce a type definition: `type [Name] string`.
3.  The generator should produce a `const` block containing all symbols defined in the Avro enum.
4.  Constant names should be constructed by concatenating the Enum name and the Symbol name, formatted in PascalCase (UpperCamelCase).
5.  The value of each constant should be the original string representation of the Avro symbol.
6.  The enum type definitions and their `const` blocks should be emitted at the top of the generated file, directly after the import block and before all of the generated struct definitions.

**Example Output:**
For an Avro enum named `Cards` with symbols `["SPADES", "HEARTS"]`:
```go
type Cards string

const (
	CardsSpades Cards = "SPADES"
	CardsHearts Cards = "HEARTS"
)
```

If enum generation is disabled (the default), the behavior remains unchanged, and enums are treated as `string`.

**Files to modify**: cmd/avrogen/main.go, gen/gen.go, gen/output_template.tmpl