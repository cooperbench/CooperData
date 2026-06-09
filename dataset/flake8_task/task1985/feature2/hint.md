Two related changes in `src/flake8/plugins/pyflakes.py` and one in `setup.cfg`.

- In `FLAKE8_PYFLAKES_CODES`, add `"TStringMissingPlaceholders": "F543"` (place it near the neighboring `FStringMissingPlaceholders`/`F541` entry).
- Add a class-level attribute `show_names = False` to `FlakesChecker`.
- In `add_options`, register `--pyflakes-show-names` with `action="store_true"`, `default=False`, and `parse_from_config=True`.
- In `parse_options`, set `cls.show_names = options.pyflakes_show_names`.
- In `run`, compute `msg_name = type(message).__name__` and `code = FLAKE8_PYFLAKES_CODES.get(msg_name, "F999")`. When `self.show_names` is true, emit `"{code} ({msg_name}) {message text}"`; otherwise `"{code} {message text}"`.
- In `setup.cfg`, add `typing-extensions>=4.0.0` to `install_requires`.

Files: `src/flake8/plugins/pyflakes.py`, `setup.cfg`
