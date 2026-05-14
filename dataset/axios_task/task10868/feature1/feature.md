**Title**: progressEventReducer crashes on malformed or missing progress events

Currently, `progressEventReducer` assumes that the incoming event object is always defined and contains a numeric `loaded` property. In certain environments, such as React Native 0.79+, XHR upload progress events can occasionally be emitted as `undefined` or lack expected properties. This leads to runtime errors like `Cannot read property 'loaded' of undefined` or `Cannot read property 'lengthComputable' of undefined`.

The `progressEventReducer` should be updated to defensively handle malformed events. If the event object is missing, or if the `loaded` property is not a number, the reducer should skip the update and avoid triggering the progress listener. 

This change must not prevent subsequent valid events from being processed; if a malformed event is followed by a valid one, the progress listener should resume normal operation.

**Files to modify**: lib/helpers/progressEventReducer.js