**Title**: Add `{percent_precise}` style key for progress bars

Currently, the `{percent}` template key renders the progress percentage as a whole integer. For large datasets, this integer updates too infrequently to show meaningful incremental progress.

A new `{percent_precise}` template key should be added to `ProgressStyle`. It should render the current percentage with exactly 3 fractional digits. This follows the naming convention of existing precise keys like `elapsed_precise` and `eta_precise`.

```rust
// Example template usage:
ProgressStyle::with_template("{wide_bar} {percent_precise}%")

// Expected output formats:
// "0.000%"
// "10.000%"
// "100.000%"
```

**Files to modify**: src/lib.rs, src/style.rs