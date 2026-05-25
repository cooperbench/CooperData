**Title**: Pluralization support and post-processing in Locales

The `Locale` class currently assumes a simple singular/plural dichotomy for humanizing time deltas, which is insufficient for languages with complex pluralization rules (like Slovenian) or for locales that require final string transformations.

The `Locale` class and its subclasses should be updated to support more flexible timeframe formatting and a post-processing hook.

### Pluralization Support
The `timeframes` dictionary in a `Locale` should now accept mappings or callables in addition to strings:
- **Mapping**: If a value is a dictionary, `Locale` should use a new method `_get_plural_key(n)` to determine which key to use (e.g., "one", "two", "few", "other"). The default implementation of `_get_plural_key` should return "one" if `n == 1` and "other" otherwise.
- **Callable**: If a value is a callable, it should be passed the absolute integer delta and return the formatted string.

The `SlovenianLocale` should be updated to utilize this mapping support. Its `_get_plural_key` implementation should handle its specific dual and paucal forms based on `n % 100`.

### Post-Processing
A new method `_post_process(humanized)` should be added to the `Locale` class. This method should be called on the final string before it is returned by `describe`, `describe_multi`, and `_format_relative`. By default, it should return the string unchanged. This allows locales to perform final adjustments (like casing or whitespace handling) regardless of whether the delta was past, future, or "now".

### Example Usage
```python
class CustomLocale(Locale):
    # Support for complex plurals via mapping
    timeframes = {
        "hour": {"one": "one hour", "two": "two hours", "other": "{0} hours"}
    }
    
    def _get_plural_key(self, n):
        if n == 1: return "one"
        if n == 2: return "two"
        return "other"

    # Support for final string transformation
    def _post_process(self, humanized):
        return humanized.upper()
```

**Files to modify**: arrow/locales.py