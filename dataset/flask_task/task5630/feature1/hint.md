The core change is in `load_dotenv` and `_env_file_callback` in `src/flask/cli.py`, plus a new `load_dotenv_defaults` attribute on `ScriptInfo`.

- `load_dotenv` gains a `load_defaults: bool = True` parameter. Instead of loading files sequentially with `dotenv.load_dotenv` (which respects existing env vars), it now builds a single `dict` by merging `.flaskenv` then `.env` (via `dotenv.dotenv_values`) then the explicit `path`, and finally applies only keys not already in `os.environ`. The return value changes from "at least one file found" to `bool(data)` — true if the merged dict is non-empty.
- `ScriptInfo.__init__` gets a `load_dotenv_defaults: bool = True` parameter; the stored attribute is `get_load_dotenv(load_dotenv_defaults)`, not the raw value.
- `_env_file_callback` is reworked to fire even when `value is None`: the `import dotenv` check is moved outside the `if value is None` guard (only raise `BadParameter` if `value is not None`), and `load_dotenv(value, load_defaults=ctx.obj.load_dotenv_defaults)` is called whenever `value is not None or ctx.obj.load_dotenv_defaults`.
- `FlaskGroup.make_context` drops its own `load_dotenv()` call and instead passes `load_dotenv_defaults=self.load_dotenv` when constructing `ScriptInfo`, letting the eager callback handle everything.
- When calling `load_dotenv` with a path that doesn't exist and `load_defaults=False`, it must return `False`.

File: `src/flask/cli.py`
