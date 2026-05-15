**Title**: ensure! macro should support error: keyword for custom errors

The `ensure!` macro currently accepts a boolean condition followed by an optional format string and arguments. If the condition is false, it returns an error constructed from that message.

The macro should be extended to support an `error:` keyword followed by an expression. This allows users to provide a specific error instance (such as a custom `thiserror` type) instead of a generated string message. 

This syntax should be supported in both the "fancy" comparison mode and the standard boolean mode:
- **Boolean mode**: `ensure!(condition, error: expr)`
- **Comparison mode**: `ensure!(lhs == rhs, error: expr)`

When the `error:` keyword is present, the macro should return the result of the expression (converted to an `anyhow::Error`) if the condition evaluates to false.

```rust
// Currently supported
ensure!(x == y, "values must be equal, got {} and {}", x, y);

// New supported syntax
ensure!(x == y, error: MyCustomError::Mismatch);
ensure!(user.is_authorized(), error: MyCustomError::Unauthorized);
```

**Files to modify**: src/ensure.rs