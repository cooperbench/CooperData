Add a fourth `config` parameter to `progressEventReducer`. When `config` is a number, treat it as `{total: config}`; otherwise use it as an options object. Pass `opts.samplesCount` and `opts.minSampleInterval` to the `speedometer` call (falling back to 50 and 250). Override `total` from `opts.total` if present, and cap `loaded` with `!== undefined` instead of `!= null`.

A few behavioral requirements to get right:
- Return early immediately if `e` is null/undefined (before any other logic).
- `minUpdateBytes` throttle: skip the notification if `opts.minUpdateBytes > 0 && progressBytes < opts.minUpdateBytes && loaded < total && bytesNotified > 0` — the first notification (bytesNotified === 0) and the final one (loaded >= total) must always fire.
- After building the `data` object, add `data.bytesRemaining = total - loaded` when `total !== undefined`.
- Add `data.estimatedTimestamp = Date.now() + data.estimated * 1000` when `data.estimated !== undefined`.

File: `lib/helpers/progressEventReducer.js`
