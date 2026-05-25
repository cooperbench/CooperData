**Title**: progressEventReducer should support advanced configuration and additional progress metadata

The `progressEventReducer` currently accepts `listener`, `isDownloadStream`, and `freq` arguments. It should be updated to accept a fourth `config` argument to allow more control over progress tracking and to provide more detailed metadata to the listener.

The `config` parameter should accept either a number (serving as a shorthand for the total number of bytes) or an object with the following optional properties:
- `total`: Overrides the `total` value provided by the progress event.
- `samplesCount`: The number of samples used for calculating the progress rate (previously hardcoded to 50).
- `minSampleInterval`: The minimum time interval in milliseconds between samples (previously hardcoded to 250).
- `minUpdateBytes`: A threshold for throttling. If the bytes loaded since the last notification are less than this value, the update should be skipped. This check should be ignored for the very first notification and the final notification (when `loaded` reaches `total`).

The progress data object passed to the `listener` should be enhanced with the following properties:
- `bytesRemaining`: The remaining bytes to be processed (`total - loaded`), provided a total is known.
- `estimatedTimestamp`: If an `estimated` time (seconds remaining) is calculated, this should be the absolute completion timestamp in milliseconds (`Date.now() + estimated * 1000`).

The reducer should also handle cases where the progress event itself is null or undefined by returning early.

```javascript
// Example usage with config object
const reducer = progressEventReducer(myListener, false, 3, {
  total: 1000,
  minUpdateBytes: 100,
  samplesCount: 10,
  minSampleInterval: 100
});

// Example usage with shorthand total
const reducer = progressEventReducer(myListener, false, 3, 5000);
```

**Files to modify**: lib/helpers/progressEventReducer.js