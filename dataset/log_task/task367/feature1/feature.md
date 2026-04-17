**Title**: Modernize codebase and refactor unsafe Box usage

**Pull Request Details**

**Description**:
This cleanup PR modernizes the codebase following a bump in the minimum supported rustc version (MSRV). It replaces manual unsafe memory management with standard library alternatives and updates trait object syntax to comply with modern Rust idioms.

**Technical Background**:
With the increase of the MSRV, the project can now leverage standard library features that were previously unavailable or required manual workarounds. Specifically, the codebase contained a re-implementation of `Box::leak` using raw pointers and `unsafe` blocks. Additionally, older versions of Rust allowed trait objects without the `dyn` keyword, which is now deprecated and less explicit.

**Solution**:
The implementation performs three primary cleanup tasks:
- **Standardize Memory Leaking**: Replaced manual `Box::into_raw` calls with the standard `Box::leak` method, reducing the number of `unsafe` blocks in the crate.
- **Trait Object Explicitly**: Added the `dyn` keyword to all trait objects (e.g., `dyn Error`, `dyn Visitor`, `dyn Log`) throughout the key-value and logging modules.
- **Lifetime Simplification**: Removed redundant `'static` lifetime annotations from several static items where they were no longer required or were implicitly handled.

**Files Modified**
- `src/kv/error.rs`
- `src/kv/source.rs`
- `src/kv/value/internal.rs`
- `src/kv/value/mod.rs`
- `src/kv/value/test.rs`
- `src/lib.rs`
- `tests/filters.rs`