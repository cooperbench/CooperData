Three files need touching. In `stage1_arg_parser` (options.py), add `--ignore-missing-config` as a store_true argument with `default=False`. In `load_config` (config.py), add an `ignore_missing_config: bool = False` keyword argument; the existing primary-config check already raises on a failed `cfg.read` — gate that raise behind `not ignore_missing_config`. The extra-config loop (`for filename in extra`) currently silently swallows missing files — it needs the same pattern: raise `ExecutionError` with message `"The specified config file does not exist: {filename}"` unless `ignore_missing_config` is True. Finally, thread `args0.ignore_missing_config` through the `load_config` call in `parse_args.py`.

- Error message format: `"The specified config file does not exist: {path}"` (used for both `--config` and `--append-config` missing files)
- Default behavior (flag absent) must still raise for missing extras — that was previously silent, so this is also a bug fix bundled in
- `ignore_missing_config=True` should produce an empty config (no sections) without raising

Files: `src/flake8/main/options.py`, `src/flake8/options/config.py`, `src/flake8/options/parse_args.py`
