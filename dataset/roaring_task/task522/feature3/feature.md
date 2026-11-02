**Title**: EachRange() iterator for contiguous bit ranges

`Bitmap` currently lacks an efficient way to iterate over contiguous blocks of set bits. Users must manually group individual bits from existing iterators, which is inefficient for dense bitmaps or those using run-length encoding.

A new method `EachRange(mergeAcross bool) iter.Seq2[uint32, uint64]` should be added to `Bitmap`. It yields ranges as `(start, end)` pairs where `start` is inclusive and `end` is exclusive. The `end` value is a `uint64` to safely represent the value $2^{32}$ (the exclusive end of a range that includes the maximum possible `uint32` bit).

The `mergeAcross` parameter determines how ranges that span container boundaries (multiples of 65,536) are handled:
- If `true`, contiguous bits that cross from one container to the next should be yielded as a single merged range.
- If `false`, ranges are strictly bounded by their parent container; a range ending at a container boundary will be yielded separately from a range starting at the beginning of the next container.

The implementation should efficiently identify contiguous runs within all internal container types (array, bitmap, and run-length encoded).

For callers that want to collect the yielded pairs, an exported struct `BitRange` should also be added, representing a contiguous range of set bits `[Start, End)` and declaring exactly two fields, in this order: `Start uint32` followed by `End uint64`.

```go
bm := New()
bm.AddRange(10, 20)
bm.AddRange(0xFFF0, 0x10010) // Spans container boundary at 0x10000 (65536)

// With mergeAcross = true
// Yields: (10, 20), (65520, 65552)

// With mergeAcross = false
// Yields: (10, 20), (65520, 65536), (65536, 65552)
```

**Files to modify**: iter.go