**Title**: Capture caller location in anyhow::Error

`anyhow::Error` currently captures backtraces (when enabled) but does not provide a mechanism to access the specific source code location (file, line, and column) where an error was instantiated. 

A new public method should be added to `anyhow::Error`:
```rust
pub fn location(&self) -> Option<&'static core::panic::Location<'static>>
```

This method should return the source location where the error was created or where context was last added. To support this, the following entry points should be updated to capture the caller's location using `#[track_caller]`:

1.  **Macros**: `anyhow!` and `bail!` invoked with a format string (`anyhow!("literal")`, `anyhow!("fmt {}", arg)`) should capture the site of the macro expansion.
2.  **Constructors**: `Error::new` and `Error::msg`.
3.  **Conversions**: The `From` implementation that converts standard library errors or other compatible types into `anyhow::Error`.
4.  **Context**: The inherent `Error::context(self, context)` method. When context is added to an error this way, the location returned by `location()` should be updated to the call site of `.context(..)` rather than staying at the original error's site. Propagating the caller's location through the `Context` extension trait on `Result`/`Option` is out of scope for this change.

The captured location must be preserved even as the error is moved or converted. If the internal representation of the error relies on specific memory layouts (such as pointer casting to access vtables), these must be maintained or updated to ensure that adding location metadata does not corrupt the error object's state.

**Files to modify**: src/error.rs, src/lib.rs, src/ptr.rs