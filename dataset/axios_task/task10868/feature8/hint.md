Refactor `progressEventReducer` in `lib/helpers/progressEventReducer.js`. Extract state management into an internal `ProgressTracker` class that holds the speedometer, `startTime`, `bytesNotified`, and `lastRate`. The function signature gains a fourth parameter `options` — if it's a number treat it as `{ total }`, otherwise use it as a config object supporting `samplesCount`, `minSampleInterval`, and `startTime`.

Key behavioral requirements:
- `elapsed` is `(Date.now() - startTime) / 1000` in seconds.
- `estimatedArrival` is `new Date(Date.now() + estimated * 1000)` when `estimated` is defined; otherwise omit it.
- `totalDuration` is `elapsed + estimated` when `estimated` is defined; otherwise omit it.
- Trend logic: on the first event, `trend` is `'stagnant'` if `rate === 0`, else `'stable'`; on subsequent events, `'accelerating'` if `rate > lastRate * 1.1`, `'slowing'` if `rate < lastRate * 0.9`, else `'stable'`.
- When `options` is a number (total override), the `total` field in the emitted data must use that override value, not the event's `total`.
- Skip the listener call entirely if the event is `null` or `undefined`; a bare `{}` event (no `loaded`) should emit with `loaded: 0`.
- The `download`/`upload` flag is still set on the data object before calling the listener.

File: `lib/helpers/progressEventReducer.js`
