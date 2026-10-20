**Title**: Support ignoring missing configuration files via --ignore-missing-config

A configuration file specified via the `--config` command-line option already raises an `ExecutionError` if it does not exist, while a file specified via `--append-config` is currently skipped silently. Both options should behave consistently: a file that cannot be read should raise a `flake8.exceptions.ExecutionError` whose message is `The specified config file does not exist: <path>`, where `<path>` is the file that was requested. Raising for missing configuration can however be restrictive in CI environments or shared shell aliases where a specific config file is preferred but not guaranteed to exist in every project directory.

A new boolean flag `--ignore-missing-config` should be added. When this flag is enabled, Flake8 should skip any files specified by `--config` or `--append-config` that are not found on disk, rather than raising an error; configuration discovery and the files that do exist are still honoured. 

The default value for `--ignore-missing-config` should be `False` to preserve existing behavior. The `load_config` function should be updated to accept an `ignore_missing_config` keyword argument to facilitate this check during the configuration loading phase.

```bash
# Currently raises ExecutionError: The specified config file does not exist: missing.cfg
flake8 --config missing.cfg .

# Should proceed without error when the flag is present
flake8 --ignore-missing-config --config missing.cfg .
```

**Files to modify**: src/flake8/main/options.py, src/flake8/options/config.py, src/flake8/options/parse_args.py