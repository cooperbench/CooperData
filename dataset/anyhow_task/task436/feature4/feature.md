**Title**: Support tagging anyhow::Error with a u64 value

`anyhow::Error` currently lacks a way to store arbitrary metadata alongside the error and backtrace. It should support a `u64` "tag" that can be used to store status codes, error categories, or other numeric identifiers directly on the error object.

The `Error` type should expose the following public methods:
- `tag(&self) -> u64`: Returns the current tag value.
- `set_tag(&mut self, tag: u64)`: Sets a new tag value.
- `has_tag(&self) -> bool`: Returns `true` if the tag is non-zero, `false` otherwise.

Newly created errors (via `anyhow!`, `Error::new`, or `Into` conversions) should default to a tag of `0`. The tag must be stored within the error's internal representation so that it persists for the lifetime of the `Error` instance. Because the internal layout of the error object changes to accommodate this field, internal pointer logic for accessing the vtable may need adjustment to ensure it accounts for the new field's position.

**Files to modify**: src/error.rs, src/lib.rs, src/ptr.rs