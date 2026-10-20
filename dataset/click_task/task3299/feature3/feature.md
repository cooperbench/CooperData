**Title**: Customizing the default value format in help text

Currently, when `show_default=True` is used on an option, Click appends the default value to the help text using a hardcoded format (typically `[default: <value>]`). There is no way to change this label or the surrounding structure globally or per-option.

A new parameter `show_default_format` should be added to `click.Option` and `click.Context` (accessible via `context_settings`). This parameter accepts a format string that can contain a `{default}` placeholder.

The format string should be resolved using the following precedence:
1. The `show_default_format` value defined on the `Option`.
2. The `show_default_format` value defined on the current `Context`.
3. The `show_default_format` value inherited from a parent `Context`.
4. The legacy system default: `_("default: {default}")`.

When a custom format is provided, it should be applied to the default value's string representation. Click shows an empty-string default as the literal `""`, and it keeps doing so when the format comes from a `Context`; an option that sets its own `show_default_format`, however, treats an empty-string default as plain empty text, so no default fragment is added to that option's help text at all.

```python
@click.command(context_settings={"show_default_format": " (def: {default})"})
@click.option("--count", default=42, show_default=True)
def cli(count):
    pass
# Help output for --count: [ (def: 42)]

@click.command()
@click.option(
    "--name", 
    default="guest", 
    show_default=True, 
    show_default_format=" [defaults to {default}]"
)
def other_cli(name):
    pass
# Help output for --name: [ [defaults to guest]]
```

**Files to modify**: src/click/core.py