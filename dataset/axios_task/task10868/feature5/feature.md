**Title**: progressEventReducer should support total override and bytesRemaining

The `progressEventReducer` currently calculates progress metrics based strictly on the properties provided by the underlying progress event. It should be enhanced to allow manual overrides of the total byte count and to provide more granular progress information.

The `progressEventReducer` function should accept a fourth argument, `options`. This parameter can be either an object with a `total` property or a number (which serves as a shorthand for the total). 

When a total override is provided:
- It takes precedence over the `total` provided in the event object.
- `lengthComputable` should be `true` in the resulting progress data.
- The `loaded` value reported to the listener should be clamped so it does not exceed the `total`.
- The `progress`, `estimated` time, and other calculations should use this overridden total.

Additionally, the progress data object passed to the listener should include a new `bytesRemaining` property. This property should represent the difference between the `total` and the `loaded` bytes, provided the total is known.

The reducer should also be updated to handle cases where the event object itself is null or undefined by returning early.

```javascript
// Usage with options object
progressEventReducer(listener, false, 3, { total: 1000 });

// Usage with shorthand number
progressEventReducer(listener, false, 3, 1000);

// Resulting data object passed to listener:
// {
//   loaded: 200,
//   total: 1000,
//   progress: 0.2,
//   bytesRemaining: 800,
//   lengthComputable: true,
//   ...
// }
```

**Files to modify**: lib/helpers/progressEventReducer.js