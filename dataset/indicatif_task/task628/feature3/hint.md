The `"percent"` arm in `src/style.rs` currently uses `{:.*}` with precision 0, which rounds freely to 100. Replace that with an explicit `round() as u64`, then clamp to 99 when the rounded value hits 100 but the bar isn't actually done. "Done" means `state.pos() >= len` for a known length, or `false` when `len` is `None` (unknown length must never show 100). The doc comment for `{percent}` in `src/lib.rs` should also be updated to mention the cap.

Key behavioral requirements:
- 999/1000 must display `99`, not `100`; 1000/1000 must display `100`
- When total length is `None`, the value is always capped at 99 (never 100), even at high positions
- When total length is `0` and position is `0`, display `100` (pos >= len is satisfied)

Files: `src/style.rs`, `src/lib.rs`
