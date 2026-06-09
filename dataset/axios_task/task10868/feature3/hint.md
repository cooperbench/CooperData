Update `progressEventReducer` in `lib/helpers/progressEventReducer.js` to accept a fourth parameter `minUpdatePercent = 0`. Inside the throttled callback, track `startTime` (set on first call) and `lastNotifiedPercent` (initialized to `-1`). Compute `percent` as `Math.round((loaded / total) * 100)` (or `0` if total is unknown). When `minUpdatePercent > 0` and total is known, skip calling the listener if the percent change since last notification is below the threshold — but always fire on the first event and always fire when `loaded === total`. After passing the guard, update `lastNotifiedPercent`.

For the enriched data object:
- `percent`: integer (0–100), `0` when total is unknown
- `averageRate`: `loaded / elapsed` in bytes/sec (where elapsed is seconds since `startTime`); omit if elapsed is 0
- `estimated`: remaining time using the instantaneous `rate` (not average rate) — keep existing formula `(total - loaded) / rate`
- `estimatedTotal`: `elapsed + estimated` when `estimated` is defined, otherwise omit
- `lastEventTime`: `Date.now()` at the time the event is processed

`averageRate` uses wall-clock elapsed from start of the request, not the speedometer rate. `estimatedTotal` must be `undefined` (not present) when total is unknown.

File: `lib/helpers/progressEventReducer.js`
