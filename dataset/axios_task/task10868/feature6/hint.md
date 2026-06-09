Modify `progressEventReducer` in `lib/helpers/progressEventReducer.js`. Add closure variables for `startTime`, `isPaused`, `lastPauseTime`, `totalPausedTime`, and `lastData` before the `return throttle(...)` call. Inside the throttled handler:

- Guard against null/falsy events and events where `e.loaded` is not a number (drop them silently).
- Handle `e.type === 'pause'` and `e.type === 'resume'` by updating `isPaused` and `totalPausedTime`, then immediately calling `listener` with the updated `lastData` — but only if `startTime` has been set (i.e. at least one real progress event has fired); pause/resume before the first event must produce no listener call.
- Similarly, `resume` when not currently paused and `pause` when already paused must be no-ops.
- While `isPaused` is true, ignore incoming progress events.
- Set `startTime` on the first valid progress event. Compute `elapsed = (now - startTime - totalPausedTime) / 1000` and `duration = (now - startTime) / 1000`, and include both plus `isPaused` in the data object passed to the listener. Store each emitted data object in `lastData` so pause/resume events can re-emit it with updated timing fields.

File: `lib/helpers/progressEventReducer.js`
