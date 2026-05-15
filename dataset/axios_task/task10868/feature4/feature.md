**Title**: progressEventReducer should detect stalled transfers

`progressEventReducer` currently tracks progress and transfer rates but does not indicate if a transfer has stopped making progress.

The `progressEventReducer` function should accept an optional `config` object as its fourth argument. This object should support a `stalledThreshold` property (integer, milliseconds), which defaults to `1000`.

The progress data object passed to the `listener` should include a new `stalled` boolean property. A transfer should be marked as `stalled: true` if the time elapsed since the last time `loaded` bytes increased is greater than or equal to the `stalledThreshold`. If the `loaded` value increases in a subsequent event, the transfer is no longer considered stalled.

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