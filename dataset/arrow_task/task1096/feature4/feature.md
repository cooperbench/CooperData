**Title**: Locale classes must define a native_name attribute

Currently, `Locale` subclasses in `arrow` define metadata like `names`, `past`, and `future`, but there is no standardized way to retrieve the name of the language in its own script (the "native name"). 

All `Locale` subclasses should now require a `native_name` class attribute. This attribute should be a string representing the name of the locale in its native language (e.g., "English" for `EnglishLocale`, "Español" for `SpanishLocale`, "日本語" for `JapaneseLocale`).

The following validation logic should be implemented:
- The `Locale` base class `__init__` method should check for the presence of `native_name`. If it is missing, it should raise a `ValueError` with a message indicating the class must define it.
- The `get_locale` function should verify that the instantiated locale has a `native_name` attribute before returning it, raising a `ValueError` if it is missing.

This is a global contract: every locale class registered in the locale map must define a non-empty `native_name` string. That covers all existing concrete locale implementations in `arrow/locales.py`, which must be updated to include their respective `native_name`, and equally any locale class added to the module afterwards.

```python
# Example of expected behavior for custom locales
class CustomLocale(arrow.locales.Locale):
    names = ["custom"]
    # Missing native_name

# Should raise ValueError: Locale class CustomLocale must define 'native_name'
instance = CustomLocale() 

# Existing locales should now expose the attribute
en = arrow.locales.get_locale("en")
print(en.native_name)  # "English"

it = arrow.locales.get_locale("it")
print(it.native_name)  # "Italiano"

es = arrow.locales.get_locale("es")
print(es.native_name)  # "Español"

fr = arrow.locales.get_locale("fr")
print(fr.native_name)  # "Français"
```

**Files to modify**: arrow/locales.py