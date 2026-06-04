Add `EachRange(mergeAcross bool) iter.Seq2[uint32, uint64]` to `Bitmap` in `iter.go`, plus an exported `BitRange` struct (`Start uint32`, `End uint64`) and an unexported `containerScanner` helper struct with a `next()` method that walks `highlowcontainer.keys` and `highlowcontainer.containers`. The iterator must handle all three internal container types:

- `*runContainer16`: each interval yields `(hs | iv.start, hs | iv.start + iv.length + 1)`
- `*arrayContainer`: scan consecutive values to collapse them into ranges
- `*bitmapContainer`: word-by-word scan using trailing-zero/trailing-one counts; a run extending to the end of a word must scan forward through full `0xFFFF…` words and into the next partial word, advancing `i` accordingly

The `mergeAcross` parameter controls whether a pending range whose end equals the next range's start gets extended rather than flushed — use a `pendingStart`/`pendingEnd`/`hasPending` pattern and flush the final pending range after the loop. The `End` field is `uint64` (not `uint32`) to represent the exclusive end `2^32` when a range runs to the very last bit.

Files: `iter.go`
