**Title**: Request should parse ui_locales as a list of strings

The `ui_locales` parameter in the `Request` class currently defaults to `None` and is treated as a raw string if provided. Per OpenID Connect specifications, `ui_locales` is a space-separated list of BCP47 language tags.

The `Request` object should parse this parameter into a list of strings. If the parameter is missing from the request, it should default to an empty list `[]`. If provided in the query string or request body (e.g., `ui_locales=en-US+fr-CA`), it should be split into its constituent parts, preserving their order. Any run of whitespace acts as a single separator and leading/trailing whitespace is ignored, so the resulting list never contains empty strings (e.g. `ui_locales=en-US++fr-CA`, which decodes to `en-US  fr-CA`, yields `["en-US", "fr-CA"]`).

Additionally, `Request` should provide a public method `is_ui_locale_supported(locale)` which returns a boolean indicating whether the specified locale string is present in the `ui_locales` list.

```python
# Example behavior
req = Request("https://example.com/?ui_locales=en-US+fr-CA")
req.ui_locales  # Should be ["en-US", "fr-CA"]
req.is_ui_locale_supported("en-US")  # Should be True
req.is_ui_locale_supported("de-DE")  # Should be False

req_empty = Request("https://example.com/")
req_empty.ui_locales  # Should be []
```

**Files to modify**: oauthlib/common.py