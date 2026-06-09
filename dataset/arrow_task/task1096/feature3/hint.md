Two changes needed:

- In `arrow/locales.py`, replace the plain `_locale_map` dict with a `LocaleMap` subclass that has a `get_locale_cls(name)` method doing normalized lookup first, then base-language fallback (split on `-`, take index 0). Add a module-level `_default_locale = "en-us"` string. Update `get_locale()` to call `get_locale_cls`, then fall back to `_locale_map.get(_default_locale)` before raising. The `ValueError` message should use the *normalized* form of the requested name (lowercase, underscores to hyphens), not the raw input. Add `set_default_locale(name)` at module level — it normalizes the name, checks it exists in `_locale_map` directly (no fallback), raises `ValueError` with the normalized name if not, and updates `_default_locale`.
- In `arrow/constants.py`, add `"en-nz"` to the `DEHUMANIZE_LOCALES` set/list near the `"am"` entry.

`set_default_locale` uses an exact membership check against `_locale_map` (not the fallback logic), so passing an unregistered name always raises even if a base-language entry exists.

Files: `arrow/locales.py`, `arrow/constants.py`
