**Title**: Context should support show_default_globally to enable default value display across command trees

Currently, showing default values in help text requires setting `show_default=True` on every individual `Option` or setting it in the `context_settings` of every specific `Command`. There is no mechanism to enable this behavior once at a top-level group and have it apply to all nested subcommands.

`Context` should accept a new parameter `show_default_globally`. If a context has a parent, it should inherit the parent's `show_default_globally` value unless explicitly overridden.

When an `Option` formats its help text, the decision to show the default value should follow this precedence:
1. The `show_default` flag on the `Option` itself (if not `None`).
2. The `show_default` flag on the current `Context` (if not `None`).
3. The `show_default_globally` flag on the current `Context`.

This allows enabling default value visibility for an entire CLI application via the root group's `context_settings`.

```python
@click.group(context_settings={"show_default_globally": True})
def cli():
    pass

@cli.command()
@click.option("--name", default="guest")
def sub(name):
    # Help text for --name will now include "[default: guest]" 
    # because it inherits show_default_globally from the parent group.
    pass
```

**Files to modify**: src/click/core.py