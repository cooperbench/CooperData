**Title**: Add option to show Pyflakes message names and support F543

Currently, Flake8's Pyflakes plugin outputs error messages in the format `CODE MESSAGE`. It should be possible to include the internal Pyflakes message class name in the output to help users identify specific diagnostic types.

A new command-line and configuration option `--pyflakes-show-names` should be added. When this flag is enabled, the output format for Pyflakes errors should change to `CODE (MessageName) MESSAGE`. When disabled (the default), the output should remain `CODE MESSAGE`.

```text
# Default behavior:
F401 'os' imported but unused

# With --pyflakes-show-names:
F401 (UnusedImport) 'os' imported but unused
```

Additionally, the plugin's internal mapping of Pyflakes messages to Flake8 error codes should be updated to include `TStringMissingPlaceholders`, which should be assigned the code `F543`. 

To support these changes and modern type hinting, `typing-extensions>=4.0.0` should be added to the project's installation requirements.

**Files to modify**: setup.cfg, src/flake8/plugins/pyflakes.py