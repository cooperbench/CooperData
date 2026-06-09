Add a guard at the top of the throttled callback inside `progressEventReducer` — before any reads from the event object. The check should bail out early (returning without calling the listener) if the event is falsy or if `e.loaded` is not of type `number`. This must cover `undefined`, `null`, plain empty objects, and events where `loaded` is `null` or a string. The guard should be silent — no error thrown — and the reducer must continue working normally for valid events that come in after the malformed ones.

File: `lib/helpers/progressEventReducer.js`
