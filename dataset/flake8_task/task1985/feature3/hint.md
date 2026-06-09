Two files need changes. In `src/flake8/plugins/pyflakes.py`, add `"TStringMissingPlaceholders": "F545"` to the `FLAKE8_PYFLAKES_CODES` dict (right after the `FStringMissingPlaceholders` entry). Then extend `FlakesChecker` with two class-level hooks and a new instance method:

- `add_options`: register `--pyflakes-prefix` (default `"F"`, parse_from_config) and `--pyflakes-map` (parse_from_config, comma_separated_list=True).
- `parse_options`: store `cls.pyflakes_prefix` from `options.pyflakes_prefix` (use `getattr` with `"F"` as default) and build `cls.pyflakes_map` dict by splitting each `"Name:Code"` item on `":"` — entries without `":"` must be silently ignored.
- `_get_code(self, message)`: look up `type(message).__name__` in `self.pyflakes_map` first (map wins); otherwise fall back to `FLAKE8_PYFLAKES_CODES` (defaulting to `"F999"`), then replace the leading `"F"` with the custom prefix only when prefix differs from `"F"` and the code starts with `"F"`.
- In `run()`, replace the inline `FLAKE8_PYFLAKES_CODES.get(...)` lookup with a call to `self._get_code(message)`.

In `setup.cfg`, add `typing-extensions>=4.0.0` and `extra-dep>=1.0.0` to `install_requires`.

Files: `src/flake8/plugins/pyflakes.py`, `setup.cfg`
