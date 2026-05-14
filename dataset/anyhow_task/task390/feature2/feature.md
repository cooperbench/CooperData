**Title**: ensure! macro should support fat arrow `=>` syntax

The `ensure!` macro currently requires a comma to separate the condition from the error message and its arguments, e.g., `ensure!(condition, "error message")`. It should be updated to support a fat arrow `=>` as an alternative separator.

This syntax should be supported for both simple boolean conditions and the "fancy" comparison-based assertions (e.g., `==`, `<`, `!=`) that the macro performs. When the fat arrow is used, it replaces the first comma that would normally follow the condition.

```rust
// Simple condition
ensure!(v.is_empty() => "expected empty vector, got size {}", v.len());

// Comparison condition (fancy ensure)
ensure!(x == y => "x must equal y, but was {} and {}", x, y);
```

The behavior upon failure should remain unchanged: the macro should return an `Err` containing the formatted message. The existing comma-separated syntax must continue to work as before.

**Files to modify**: src/ensure.rs