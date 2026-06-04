This is a MSRV bump from 1.51 to 1.68 — mostly deleting compatibility shims and adopting APIs that are now unconditionally available.

- `build.rs`: switch the `match rustc_minor_version()` to a `let-else`, remove the `rustc-check-cfg` lines for the three dropped cfg flags, remove the `rustc < 52` and `rustc < 56` blocks entirely, and drop the `rustc >= 65` guard on the `std_backtrace` emission. Add `#![allow(clippy::uninlined_format_args)]` at the top.
- `src/lib.rs`: collapse the conditional `deny`/`cfg_attr`/`allow(unused_unsafe)` lint block into a single `#![deny(dead_code, unsafe_op_in_unsafe_fn, unused_imports, unused_mut)]`, add `clippy::uninlined_format_args` to the `#![allow(...)]` list, and simplify `format_err` to call `args.as_str()` directly (remove the two `cfg`-gated let bindings).
- `src/error.rs`: replace both `#[cfg(...)]` import guards for `core::panic::{RefUnwindSafe, UnwindSafe}` with a single unconditional `use core::panic::{RefUnwindSafe, UnwindSafe}`, remove the conditional `cfg` attributes on the two `impl UnwindSafe`/`impl RefUnwindSafe` blocks, and swap the `as *mut E` pointer casts to `.cast_mut()`.
- `src/ptr.rs`: replace the `as *const T` cast in `as_ptr` with `.cast_const()`.
- Test files (`tests/test_ensure.rs`, `tests/test_ffi.rs`, `tests/test_macros.rs`): add `clippy::uninlined_format_args` (and `clippy::ptr_cast_constness` in `test_ensure.rs`) to their `#![allow(...)]` lists.

Files: `build.rs`, `src/lib.rs`, `src/error.rs`, `src/ptr.rs`, `.github/workflows/ci.yml`, `Cargo.toml`
