**Title**: Enhance progressEventReducer with advanced metrics and configuration

Currently, `progressEventReducer` provides basic progress information (loaded, total, rate, estimated time). It should be enhanced to support more detailed metrics like trends, arrival times, and configurable sampling.

`progressEventReducer` should accept an optional fourth argument, `options`. If `options` is a number, it should be treated as the `total` byte count. If it is an object, it should support:
- `total`: A fixed total byte count that overrides the `total` provided by progress events.
- `samplesCount`: The number of samples used by the internal speedometer to calculate the rate (default: 50).
- `minSampleInterval`: The minimum time in milliseconds between samples (default: 250).
- `startTime`: The start timestamp in milliseconds (default: `Date.now()`).

The data object passed to the `listener` should be enriched with the following fields:
- `elapsed`: Time in seconds since the start.
- `estimatedArrival`: A `Date` object representing the estimated completion time (calculated if `estimated` time is available).
- `totalDuration`: The total estimated time for the operation in seconds (`elapsed` + `estimated`).
- `trend`: A string indicating the speed change relative to the previous notification:
    - `'stagnant'`: If the first measured rate is 0.
    - `'accelerating'`: If the current rate is more than 10% faster than the previous rate.
    - `'slowing'`: If the current rate is more than 10% slower than the previous rate.
    - `'stable'`: If the rate is within 10% of the previous rate, or if it's the first non-zero rate measured.

The reducer should ensure that `loaded` bytes never exceed the `total` bytes if the total is known. The `bytes` field should continue to represent the delta of bytes loaded since the last notification.

The reducer should also tolerate malformed progress events without throwing: a `null` or `undefined` event is dropped silently, so the `listener` is not called for it. An event object that is present but simply lacks a `loaded` property is still reported to the `listener`, with `loaded` treated as `0`. Dropping an event must not prevent subsequent events from being processed.

**Files to modify**: lib/helpers/progressEventReducer.js