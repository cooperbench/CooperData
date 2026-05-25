**Title**: Support callables in show_default and improve empty collection formatting

`click.Option` currently accepts a boolean or a string for `show_default`. This should be extended to support a callable for dynamic formatting of the default value in help text.

The `show_default` parameter should accept a callable with the signature `(Any) -> Optional[str]`. When a callable is provided, it should be passed the option's default value. If the callable returns a string, that string is used as the default value representation in the help text. If it returns `None`, the default value information should be omitted from the help text.

Furthermore, the automatic string representation of default values should be improved for empty collections and strings when `show_default` is enabled:
- Empty lists should be represented as `[]` (previously they might appear as an empty string or result in an empty join).
- Empty tuples should be represented as `()`.
- Empty strings should be represented as `""`.

```python
def custom_formatter(value):
    return "high" if value > 100 else "low"

@click.command()
@click.option("--threshold", default=150, show_default=custom_formatter)
# Help output should show: [default: high]

@click.option("--items", default=[], show_default=True)
# Help output should show: [default: []]
```

**Files to modify**: src/click/core.py