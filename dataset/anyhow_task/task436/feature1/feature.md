**Title**: Raise Minimum Supported Rust Version (MSRV) to 1.68

The project currently supports Rust versions as old as 1.51. The MSRV should be raised to 1.68. This allows for the removal of numerous compatibility shims and the adoption of modern Rust features stabilized between 1.51 and 1.68.

**Configuration Changes**
- Update `rust-version` in `Cargo.toml` to `1.68`.
- Update CI workflows to test against Rust 1.68 and remove testing for older versions (1.51, 1.52, 1.65, 1.67).

**Code Cleanup and Modernization**
- **Feature Detection**: Simplify `build.rs` by removing detection logic for features stabilized before 1.68. This includes removing the generation of `anyhow_no_fmt_arguments_as_str`, `anyhow_no_unsafe_op_in_unsafe_fn_lint`, and `anyhow_no_core_unwind_safe` cfg flags.
- **Syntax**: Use `let-else` statements (stabilized in 1.65) where appropriate, such as when parsing the rustc version in `build.rs`.
- **Pointer API**: Replace manual pointer casts (e.g., `ptr as *mut T`) with the `.cast_mut()` and `.cast_const()` methods stabilized in 1.65.
- **Core APIs**: 
    - Use `core::panic::UnwindSafe` and `RefUnwindSafe` directly. Previously, these were conditionally imported from `std` or gated by cfg flags.
    - Call `core::fmt::Arguments::as_str()` directly in `format_err` without checking for legacy compatibility.
- **Lints**: 
    - The `unsafe_op_in_unsafe_fn` lint should be denied globally in the crate root without conditional `cfg_attr` guards.
    - Add `clippy::uninlined_format_args` to the allowed lints list in the crate root to suppress warnings from newer Clippy versions regarding format string arguments.

**Files to modify**: .github/workflows/ci.yml, Cargo.toml, build.rs, src/error.rs, src/lib.rs, src/ptr.rs