**Title**: Change logger initialization to panic on error and introduce try_init

**Pull Request Details**

**Description**:
This change modifies the `env_logger::init()` function to return `()` and panic on failure instead of returning a `Result`. It introduces `try_init()` as a new method for users who prefer to handle initialization errors manually without panicking.

**Technical Background**:
In the majority of Rust applications, failing to initialize a global logger is considered a fatal configuration error. Previously, the `init()` API returned a `Result`, which forced nearly all users to append `.unwrap()` to the call. This change aligns the API with common usage patterns, reducing boilerplate while maintaining the ability to handle errors via the new `try_` prefixed methods.

**Solution**:
The existing `init()` and `Builder::init()` methods were renamed to `try_init()`, maintaining their original behavior of returning a `Result`. New `init()` methods were implemented that return `()` and call the underlying `log::set_logger` logic, which panics if a global logger has already been initialized. Documentation, examples in the README, and internal tests were updated to use the simplified `init()` call where appropriate.

**Files Modified**
- `README.md`
- `env/src/lib.rs`
- `src/lib.rs`
- `tests/filters.rs`
- `tests/max_level_features/main.rs`