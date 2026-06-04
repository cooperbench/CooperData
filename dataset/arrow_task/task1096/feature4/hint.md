Two changes in `arrow/locales.py`, both straightforward:

- In `Locale.__init__`, add a guard at the top that raises `ValueError` with the message `"Locale class {self.__class__.__name__} must define 'native_name'"` if `native_name` is absent. Also add `native_name: ClassVar[str]` as a class-level annotation on `Locale` (no default value — the check happens at runtime).
- In `get_locale`, after instantiating the locale, check `hasattr(locale_instance, "native_name")` and raise `ValueError(f"Locale {normalized_locale_name!r} is missing native_name.")` before returning.
- Every concrete locale class (all ~80 of them) needs a `native_name = "..."` string added. Key values the tests pin down: `EnglishLocale` → `"English"`, `ItalianLocale` → `"Italiano"`, `SpanishLocale` → `"Español"`, `FrenchLocale` → `"Français"`. For the rest, reasonable English or native-script names are fine.

File: `arrow/locales.py`
