**Title**: Implement locale fallback and configurable default locale

Currently, `get_locale()` raises a `ValueError` if a requested locale name is not found. It should be updated to support a fallback mechanism to make the library more resilient to regional variations and missing definitions.

When `get_locale(name)` is called, it should resolve the locale using this priority:
1.  **Normalized Match**: The name is normalized (lowercase, underscores replaced with hyphens) and checked against registered locales.
2.  **Base Language Fallback**: If the normalized name contains a hyphen (e.g., `en-nz` or `fr-be`), the part before the first hyphen (e.g., `en` or `fr`) is checked.
3.  **Global Default**: If neither matches, a global default locale is used.

The global default locale should initially be `en-us`.

A new function `set_default_locale(name)` should be added to the `arrow.locales` module. It should accept a locale name, normalize it, and update the global default. If the provided name does not exist in the registered locales, it should raise a `ValueError`.

`get_locale()` should only raise a `ValueError` if the requested name, its base language, and the global default are all missing from the locale map.

Additionally, `en-nz` should be added to the `DEHUMANIZE_LOCALES` dictionary in `arrow/constants.py` to support fallback testing and dehumanization for that region.

```python
import arrow.locales

# Fallback to base language:
# If 'en-nz' is missing but 'en' exists, returns EnglishLocale
loc = arrow.locales.get_locale("en-nz")

# Fallback to default:
# Returns EnglishLocale (default en-us)
loc = arrow.locales.get_locale("non-existent")

# Change default:
arrow.locales.set_default_locale("it")
# Now returns ItalianLocale for unknown lookups
loc = arrow.locales.get_locale("non-existent")
```

**Files to modify**: arrow/constants.py, arrow/locales.py