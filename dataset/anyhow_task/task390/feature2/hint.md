Three places in `src/ensure.rs` need `=>` fat-arrow arms added alongside their existing comma counterparts:

- In `__parse_ensure!`, at the top of the `atom ()` section, add an arm that matches `$dup:tt => $($args:tt)*` and dispatches to `__fancy_ensure!($($lhs)+, $op, $($rhs)+ => $($args)*)` — this covers fancy (comparison) conditions using `=>`.
- In `__parse_ensure!`, add a fuel-exhaustion / fallback arm that triggers `__fallback_ensure!($($bail)*)` when the parser sees `=>` mid-token instead of continuing — this prevents the macro from misinterpreting `=>` as part of the expression.
- In `__fancy_ensure!`, add `($lhs:expr, $op:tt, $rhs:expr => $($args:tt)*)` that evaluates `if !($lhs $op $rhs)` and returns an `Err` built from `__anyhow!($($args)*)`.
- In `__fallback_ensure!`, add `($cond:expr => $($args:tt)*)` that delegates to the existing comma form: `$crate::__fallback_ensure!($cond, $($args)*)`.

The error message must be the formatted string itself with no extra prefix — `ensure!(x == y => "x should be equal to y, but was {} and {}", x, y)` must produce exactly `"x should be equal to y, but was 1 and 2"`, and `ensure!(x == 2 => "x is not 2")` must produce exactly `"x is not 2"`.

File: `src/ensure.rs`
