Update `progressEventReducer` in `lib/helpers/progressEventReducer.js`. The new signature is `(listener, isDownloadStream, freq = 3, options = {})`. When `options` is a number, treat it as `{ total: options }`.

Key behavioral requirements:
- Track two byte cursors: one for the last raw event (`bytesLastEvent`, used to compute the per-event delta fed to the speedometer) and one for the last notification (`bytesLastNotified`, used to compute `bytes` in the emitted data object).
- Always notify on the first event (`lastNotificationTime === 0`) and on the final event (`loaded >= total`). For intermediate events, notify if `batchSize` is set and accumulated bytes since last notification >= `batchSize`, or if `batchDelay` is set and elapsed time since last notification >= `batchDelay`. If neither is set, notify every event (existing behavior).
- The emitted object gains a `batchCount` property: how many raw events were processed since the last notification (reset to 0 after each notification). The speedometer must still be called on every event regardless of whether a notification fires.
- `config.total` overrides `e.total`; `config.samplesCount` and `config.minSampleInterval` are forwarded to the `speedometer(...)` constructor call.

File: `lib/helpers/progressEventReducer.js`
