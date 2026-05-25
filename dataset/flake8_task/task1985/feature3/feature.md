**Title**: Configurable Pyflakes error codes and prefixes

Flake8 currently hardcodes Pyflakes error codes with a fixed "F" prefix. To allow better integration with other tools and custom reporting standards, the Pyflakes plugin should support configurable error codes and prefixes.

The following configuration options should be added:

*   `--pyflakes-prefix`: Sets the prefix for Pyflakes error codes, defaulting to `F`. When set to a different value, any Pyflakes error code that normally starts with `F` should use this new prefix instead (e.g., `PY401` instead of `F401`).
*   `--pyflakes-map`: Accepts a comma-separated list of `MessageName:Code` pairs. This mapping allows overriding specific Pyflakes messages with arbitrary codes. This mapping should take precedence over the prefix customization.

```ini
# Example configuration
[flake8]
pyflakes-prefix = PY
pyflakes-map =
    UnusedImport:ERR01,
    UndefinedName:ERR02
```

In the example above, an `UnusedImport` would be reported as `ERR01`. A message like `ImportShadowedByLoopVar`, which is normally `F402`, would be reported as `PY402` because it is not in the map but is affected by the prefix change.

Additionally, the plugin should now recognize the `TStringMissingPlaceholders` message from Pyflakes, mapping it to code `F545` by default.

The project requirements in `setup.cfg` should also be updated to include `typing-extensions>=4.0.0` and `extra-dep>=1.0.0`.

**Files to modify**: setup.cfg, src/flake8/plugins/pyflakes.py