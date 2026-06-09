The `ensure!` parser in `__parse_ensure!` already handles `&mut` and `&&mut` by pushing those tokens into the buffer — it just chokes on Rust 1.82's `raw` keyword. Add four parallel arms right after those: `&raw mut`, `&raw const`, `&&raw mut`, `&&raw const`, each mirroring the `&mut`/`&&mut` neighbor and capturing `$raw` + `$const`/`$mut` into the buffer so they round-trip into the failure message.

File: `src/ensure.rs`
