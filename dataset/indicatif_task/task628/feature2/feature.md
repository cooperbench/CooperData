**Title**: Add `percent_fraction` template key to progress bar styles

Currently, the progress bar template supports a `percent` key, which renders the current position as an integer percentage of the total length (e.g., 0 to 100).

A new template key `percent_fraction` should be added. It should render the current position of the bar as a fraction of the total length, formatted as a float with exactly two decimal places. 

```rust
let style = ProgressStyle::with_template("{wide_bar} {percent_fraction}").unwrap();

// Depending on progress, {percent_fraction} renders as:
// 0.00 (at 0%)
// 0.40 (at 40%)
// 1.00 (at 100%)
```

**Files to modify**: src/lib.rs, src/style.rs