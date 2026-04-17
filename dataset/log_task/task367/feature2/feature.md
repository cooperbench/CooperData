**Title**: Migrate to dyn syntax for trait objects

**Pull Request Details**

**Description**:
This patch updates the codebase to use the `dyn` keyword for all trait objects, replacing the deprecated bare trait syntax. This change ensures compliance with modern Rust idioms and prepares the crate for future language editions.

**Technical Background**:
In older versions of Rust, trait objects were defined using the trait name directly (e.g., `&Log` or `Box<Error>`). The Rust 2018 edition introduced the `dyn` keyword to make dynamic dispatch explicit, distinguishing it from static dispatch used in generics. Using bare traits as types is now deprecated and generates compiler warnings in recent Rust versions.

**Solution**:
The implementation performs a mechanical refactor across the library to prepend `dyn` to trait identifiers used in type positions. Key areas affected include the `kv` (key-value) module's `Source`, `Visitor`, and `ToValue` traits, as well as the core `Log` trait and standard library `Error` types. This change is purely syntactical and does not alter the runtime behavior or the public API's logic.

**Files Modified**
- `src/kv/error.rs`
- `src/kv/source.rs`
- `src/kv/value/internal.rs`
- `src/kv/value/mod.rs`
- `src/kv/value/test.rs`
- `src/lib.rs`