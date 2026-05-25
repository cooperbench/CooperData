**Title**: BengaliLocale ordinal formatting should return empty string for unhandled values

The `BengaliLocale` implementation of ordinal number formatting currently returns `None` (implicitly) when a number does not match any of the specific suffix rules defined in the locale. This occurs for certain inputs, such as negative numbers. 

To ensure consistent return types and prevent potential formatting errors downstream, the ordinal formatting logic for this locale should return an empty string `""` in cases where no specific ordinal suffix is applicable, rather than `None`.

**Files to modify**: arrow/locales.py