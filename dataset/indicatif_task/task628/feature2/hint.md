In `src/style.rs`, find the match arm that handles the `"percent"` key (it calls `write_fmt` with `format_args!("{:.*}", 0, state.fraction() * 100f32)`). Add a new arm immediately after it for `"percent_fraction"` that writes `state.fraction()` formatted with `"{:.2}"` — so 40% progress renders as `0.40` and full renders as `1.00`. Also add a doc comment entry in `src/lib.rs` right after the `percent` bullet, noting that `percent_fraction` renders the current position as a fraction.

Files: `src/style.rs`, `src/lib.rs`
