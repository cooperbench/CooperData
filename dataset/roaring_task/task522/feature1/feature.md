**Title**: Efficient iteration of contiguous set bit ranges via Ranges()

The `Bitmap` type should provide a `Ranges()` method that iterates over contiguous segments of set bits as half-open `[start, end)` intervals. This is more efficient than bit-by-bit iteration for dense or run-length encoded data.

The method should return an `iter.Seq2[uint32, uint64]`. The `end` value is `uint64` to allow representing a range that includes `MaxUint32` (where `end` would be `4294967296`).

Ranges that span across internal container boundaries must be merged into a single yielded pair. For example, if bits `0xFFFE` and `0xFFFF` are set in one container and `0x10000` is set in the next, the iterator should yield a single range `[65534, 65537)`.

The implementation should be optimized for the different internal container types (run, bitmap, and array) to avoid unnecessary bit-walking where the container structure already defines boundaries.

```go
b := New()
b.AddRange(5, 10)           // bits [5, 6, 7, 8, 9]
b.Add(12)                   // bit [12]
b.AddRange(0xFFF0, 0x10010) // Spans container boundary (65520 to 65552)

for start, end := range b.Ranges() {
    // Yields:
    // 5, 10
    // 12, 13
    // 65520, 65552
}
```

**Files to modify**: iter.go