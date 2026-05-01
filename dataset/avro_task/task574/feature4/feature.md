**Title**: avrogen should support optional Go enum generation

`avrogen` currently lacks a way to toggle the generation of Go enums for Avro enums. This should be implemented as a CLI flag and a generator option, exposing the preference to the underlying template.

The `avrogen` command-line tool should support a new `-enums` boolean flag (defaulting to `false`).

In the `gen` package:
- A new functional option `WithEnums(bool)` should be added to configure the `Generator`.
- The `Generator` should store this preference.
- The data structure passed to the output template in the `Write` method should be updated to include a `GenEnums` boolean field. This allows templates to conditionally generate enum-related code based on the user's preference.

**Files to modify**: cmd/avrogen/main.go, gen/gen.go