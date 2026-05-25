**Title**: Add ReverseRanges() iterator to Bitmap for descending range iteration

Currently, the `Bitmap` type lacks a way to iterate over contiguous blocks of set bits in reverse order. A new method `ReverseRanges()` should be implemented to provide a descending iterator for these ranges.

The method should return an `iter.Seq2[uint32, uint64]`. Each yielded pair `(start, endExclusive)` represents a contiguous range of set bits `[start, endExclusive)`. The `endExclusive` value must be a `uint64` to accommodate ranges that include `MaxUint32` (where the exclusive end is $2^{32}$).

Ranges must be yielded in descending order. If a contiguous range of bits spans across multiple internal containers (e.g., crossing a 64K boundary), the iterator should merge these into a single yielded range rather than yielding them as separate fragments.

```go
b := New()
b.AddRange(5, 10)           // [5, 10)
b.Add(12)                   // [12, 13)
b.AddRange(0xFFF0, 0x10010) // [65520, 65552) - spans container boundary
b.Add(MaxUint32)            // [4294967295, 4294967296)

for start, end := range b.ReverseRanges() {
    // 1st: start=4294967295, end=4294967296
    // 2nd: start=65520,      end=65552
    // 3rd: start=12,         end=13
    // 4th: start=5,          end=10
}
```

The implementation should efficiently handle all underlying container types (array, bitmap, and run containers) while traversing the high-level container structure in reverse.

**Files to modify**: iter.go