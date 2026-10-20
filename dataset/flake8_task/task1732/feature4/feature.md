**Title**: Add --list-configs flag to display discovered configuration files

Flake8 currently discovers configuration files (such as `.flake8`, `setup.cfg`, or `tox.ini`) automatically or via the `--config` and `--append-config` flags, but it does not provide a way for users to verify which specific files are being loaded and applied.

A new boolean flag `--list-configs` should be added. When this flag is present, Flake8 should identify all configuration files it would normally load, print their absolute paths to standard output (one per line), and then exit the process with a status code of 0.

The listing should respect existing configuration discovery and override logic:
- If `--config` is specified, that file should be listed if it exists.
- If no explicit config is provided, the standard discovery logic should be used to find the primary configuration file.
- Any valid files provided via `--append-config` should be included in the list.
- If `--isolated` is used, no configuration files are loaded, so the output should be empty before exiting.
- Only files that are successfully read/loaded should be displayed.

The `load_config` function in `flake8.options.config` should be updated to accept a `list_configs` boolean keyword argument (defaulting to `False`) to drive this behaviour: when it is true, `load_config` prints the listing itself and exits with status 0 instead of returning a configuration. The value of the new command-line flag is passed through to it.

```bash
$ flake8 --append-config extra.cfg --list-configs
/home/user/project/.flake8
/home/user/project/extra.cfg
```

**Files to modify**: src/flake8/main/options.py, src/flake8/options/config.py, src/flake8/options/parse_args.py