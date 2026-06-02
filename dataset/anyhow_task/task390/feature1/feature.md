**Title**: Support raw pointer syntax in ensure! macro

The `ensure!` macro currently fails to parse the native raw pointer syntax introduced in Rust 1.82. Expressions using `&raw const` or `&raw mut` (as well as their double-ampersand counterparts `&&raw const` and `&&raw mut`) should be correctly handled by the macro's internal expression parser.

Previously, the macro's token-munching logic would break when encountering the `raw` keyword following an ampersand. The parser should be updated to recognize these sequences so that raw pointer creation can be used within `ensure!` conditions. This includes ensuring that the operators are correctly captured for both evaluation and the stringified error message produced when a condition fails.

```rust
let mut x = 1;
// Should parse and evaluate correctly:
ensure!(&raw const x != &raw mut x);
```

**Files to modify**: src/ensure.rs