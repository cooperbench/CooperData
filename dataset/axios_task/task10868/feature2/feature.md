**Title**: progressEventReducer should include elapsed time and bytesPerSecond alias

The `progressEventReducer` currently calculates several metrics for upload and download progress, such as `rate` and `estimated` time remaining. It should be extended to provide the total elapsed time of the operation and a more explicitly named transfer rate property.

The progress data object passed to the listener should include two new properties:
- `elapsed`: The number of seconds (as a float) passed since the first progress event was processed by the reducer.
- `bytesPerSecond`: A numeric value representing the current transfer rate. This should be an alias for the existing `rate` property.

If the internal rate calculation is unavailable or returns a falsy value, both `rate` and `bytesPerSecond` should be `undefined` in the resulting object. The `elapsed` timer should initialize when the first event is received, meaning the first event typically has an `elapsed` value of `0`.

```javascript
// Example of the updated progress data object
{
  loaded: 1000,
  total: 5000,
  progress: 0.2,
  bytes: 200,
  rate: 100,
  bytesPerSecond: 100, // New: matches 'rate'
  estimated: 40,
  elapsed: 1.5,        // New: seconds since the first event
  event: {...},
  lengthComputable: true,
  upload: true
}
```

**Files to modify**: lib/helpers/progressEventReducer.js