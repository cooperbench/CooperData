**Title**: Add batching and configuration options to progressEventReducer

`progressEventReducer` currently calculates progress metrics and notifies a listener on every event, subject to a fixed throttle frequency. It should be enhanced to support event batching and configurable speedometer settings to allow more efficient progress tracking.

The function signature should be updated to `(listener, isDownloadStream, freq = 3, options = {})`. If `options` is a number, it should be treated as the `total` byte count. If it is an object, it should support the following optional keys:
- `total`: Overrides the `total` provided by the progress event.
- `samplesCount`: The number of samples used by the internal speedometer (defaulting to 50).
- `minSampleInterval`: The minimum interval in milliseconds between speedometer samples (defaulting to 250).
- `batchSize`: A byte threshold. If set, notifications should only trigger once this many bytes have accumulated since the last notification.
- `batchDelay`: A time threshold in milliseconds. If set, notifications should only trigger once this much time has passed since the last notification.

Notifications should always be triggered immediately for the first event received and for the final event (where `loaded >= total`). For intermediate events, if `batchSize` or `batchDelay` are configured, the listener should only be called when those thresholds are met. If neither is configured, the existing behavior of notifying on every event (subject to `freq`) should be preserved.

The data object passed to the listener should include a new `batchCount` property, indicating how many raw events were processed since the last notification. The `bytes` property in the notification should reflect the total bytes accumulated since the last notification, rather than just the delta from the previous raw event.

The internal speedometer should be updated on every event using the byte delta since the previous event, even if no notification is triggered for that specific event.

The reducer should also handle cases where the progress event itself is null or undefined by returning early, leaving the accumulated state untouched and not notifying the listener.

```javascript
// Example: Batching every 1MB or every 1 second
const reducer = progressEventReducer(myListener, false, 3, {
  batchSize: 1024 * 1024,
  batchDelay: 1000
});
```

**Files to modify**: lib/helpers/progressEventReducer.js