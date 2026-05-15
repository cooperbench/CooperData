**Title**: progressEventReducer should support percentage-based throttling and advanced metrics

The `progressEventReducer` currently throttles progress events based on a fixed frequency. It should be updated to support throttling based on a minimum percentage change and to provide more detailed progress metrics to the listener.

The `progressEventReducer` function should accept a fourth optional parameter, `minUpdatePercent`, which defaults to `0`. 

### Throttling Logic
If `minUpdatePercent` is greater than `0` and the total size is known (`lengthComputable` is true), the reducer should skip calling the listener if the change in percentage since the last notification is less than `minUpdatePercent`. 
- The percentage should be calculated as `Math.round((loaded / total) * 100)`.
- The first event should always be notified.
- The final event (where `loaded === total`) should always be notified, regardless of the percentage change.

### Enhanced Progress Data
The data object passed to the listener should be enriched with the following new properties:
- `percent`: The integer percentage of completion (0-100). If total is unknown, this should be `0`.
- `averageRate`: The average upload/download speed in bytes per second calculated from the start of the request.
- `estimatedTotal`: The estimated total time in seconds for the entire request to complete (elapsed time + estimated remaining time). This should only be present if an estimate for remaining time is available.
- `lastEventTime`: The millisecond timestamp (`Date.now()`) when the event was processed.

The existing `estimated` property (representing remaining time) should remain, but it should be calculated using the current instantaneous rate.

**Files to modify**: lib/helpers/progressEventReducer.js