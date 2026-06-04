This is a pure style/tooling update across four files — no logic changes needed.

- `.pre-commit-config.yaml`: bump four hook versions: `pre-commit-hooks` → `v4.2.0`, `pyupgrade` → `v2.32.0`, `black` → `22.3.0`, `mypy` → `v0.950`.
- `arrow/arrow.py`: in `dehumanize`, change three `fr"..."` string prefixes to `rf"..."` (raw-then-format, not format-then-raw).
- `arrow/constants.py`: remove spaces around the `**` operator: `2 ** 32` → `2**32`.
- `tox.ini`: append `,ANN401` to the `ignore =` line in the `[flake8]` section.

Files: `.pre-commit-config.yaml`, `arrow/arrow.py`, `arrow/constants.py`, `tox.ini`
