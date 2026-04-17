**Title**: Improve logger initialization ergonomics with init and try_init split

**Pull Request Details**

**Description**:
This change updates the `log` and `env_logger` crates to provide a non-fallible `init()` function for common use cases, while moving fallible initialization to a new `try_init()` function. It removes the need for users to manually call `.unwrap()` during standard application startup.

**Technical Background**:
In the Rust `log` ecosystem, a global logger can only be initialized once per process lifetime. Previously, the `init()` functions returned a `Result<(), SetLoggerError>`, which forced nearly all users to write `env_logger::init().unwrap()`. Since most applications initialize the logger exactly once at startup, the mandatory error handling was considered unnecessary boilerplate.

**Solution**:
The implementation renames the existing fallible initialization functions to `try_init()` (for `env_logger`) and `try_set_logger()` (for the core `log` crate). New `init()` and `set_logger()` functions were introduced that return `()` and panic with a descriptive message if a logger has already been set. This follows standard Rust naming conventions where "try_" prefixes indicate fallible versions of operations.

**Files Modified**
- `README.md`
- `env/src/lib.rs`
- `src/lib.rs`