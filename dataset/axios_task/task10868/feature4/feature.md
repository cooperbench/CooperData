**Title**: progressEventReducer should detect stalled transfers

`progressEventReducer` currently tracks progress and transfer rates but does not indicate if a transfer has stopped making progress.

The `progressEventReducer` function should accept an optional `config` object as its fourth argument. This object should support a `stalledThreshold` property (integer, milliseconds), which defaults to `1000`. If the fourth argument is not an object (for example a number), it should be ignored and the default `stalledThreshold` of `1000` used; it must not throw.

The progress data object passed to the `listener` should include a new `stalled` boolean property. A transfer should be marked as `stalled: true` if the time elapsed since the last time `loaded` bytes increased is greater than or equal to the `stalledThreshold`. If the `loaded` value increases in a subsequent event, the transfer is no longer considered stalled.

The reducer should also tolerate a missing progress event: if the value passed to the returned progress handler is falsy, no progress data should be reported to the `listener` and no error should be thrown. Subsequent valid events must still be processed normally.

```javascript
// Example usage with custom threshold
const onProgress = progressEventReducer(
  (data) => {
    // data.stalled is true if no progress made for 500ms
    console.log(`Stalled: ${data.stalled}`);
  },
  true,
  3,
  { stalledThreshold: 500 }
);
```

**Files to modify**: lib/helpers/progressEventReducer.js