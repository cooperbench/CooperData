**Title**: progressEventReducer should support pause/resume and track timing metrics

`progressEventReducer` currently tracks byte counts and transfer speed but does not account for interruptions or total time elapsed. It should be updated to handle pause/resume states and include timing metadata in the progress data passed to the listener.

The reducer should recognize events with `type: 'pause'` and `type: 'resume'`. 
- When a `pause` event is received, the reducer should set an `isPaused` flag to `true`.
- When a `resume` event is received, the reducer should set `isPaused` to `false`.
- Both `pause` and `resume` events should trigger an immediate call to the listener with the current state, but only when they actually change the pause state: a `pause` received before the first progress event or while already paused, and a `resume` received while not paused, are no-ops and must not call the listener.
- While `isPaused` is `true`, any standard progress events (those containing `loaded` data) should be ignored.

The data object passed to the listener should be extended with the following properties:
- `elapsed`: The total time in seconds spent actively transferring (excluding time spent in a paused state).
- `duration`: The total wall-clock time in seconds since the first progress event was received.
- `isPaused`: A boolean indicating the current pause state.

The start time for these calculations should be established when the first valid progress event is processed.

Malformed input must be tolerated: if the event object is missing (`null`/`undefined`), or if its `loaded` property is not a number, the reducer should skip the update without throwing and without calling the listener. Subsequent valid events must still be processed normally.

```javascript
// Example of the updated data object structure
{
  loaded: 50,
  total: 100,
  progress: 0.5,
  elapsed: 1.5,   // Time spent active
  duration: 3.5,  // Total time since start (e.g., includes 2s pause)
  isPaused: false,
  // ... existing fields like bytes, rate, estimated, etc.
}
```

**Files to modify**: lib/helpers/progressEventReducer.js