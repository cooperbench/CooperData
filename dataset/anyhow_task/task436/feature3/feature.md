**Title**: Modernize raw pointer casts to use cast_mut and cast_const

The crate currently uses `as` casts to change the constness of raw pointers. These should be updated to use the modern `.cast_mut()` and `.cast_const()` pointer methods.

In `src/error.rs`, when obtaining pointers to the internal error object (e.g., via `ptr::addr_of!`), the code should use `.cast_mut()` instead of casting with `as *mut E`. In `src/ptr.rs`, the `as_ptr` method should use `.cast_const()` to return the constant pointer.

A new hidden public method `__anyhow_ptr_modernization_check()` should be added to the `Error` type. This method should contain a sequence of pointer casts that verify the availability of these methods on the current toolchain:

```rust
let i = 0;
let p: *const i32 = &i;
let _ = p.cast_mut();
let m: *mut i32 = p.cast_mut();
let _ = m.cast_const();
```

This modernization ensures the crate utilizes explicit pointer transformation methods where available rather than general-purpose `as` casts.

**Files to modify**: src/error.rs, src/ptr.rs