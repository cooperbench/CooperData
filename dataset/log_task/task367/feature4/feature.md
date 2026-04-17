**Title**: Use Box::leak to simplify global logger initialization

**Pull Request Details**

**Description**:
This change replaces manual raw pointer manipulation with the `Box::leak` method when setting a boxed global logger. This refactor simplifies the implementation and removes unnecessary `unsafe` blocks.

**Technical Background**:
The `log` crate requires the global logger to have a `'static` lifetime. When a logger is provided as a `Box<Log>`, the crate must "leak" the box to obtain a static reference that persists for the lifetime of the program. Previously, this was achieved by converting the box to a raw pointer and dereferencing it within an `unsafe` block.

**Solution**:
The implementation replaces the pattern of `unsafe { &*Box::into_raw(logger) }` with `Box::leak(logger)`. `Box::leak` is a safe abstraction introduced in Rust 1.26 that consumes the box and returns a mutable reference with a static lifetime, making the manual pointer conversion and associated `unsafe` blocks redundant.

**Files Modified**
- `src/lib.rs`
- `test_max_level_features/main.rs`