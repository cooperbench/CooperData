Three coordinated changes, all in `src/flask/cli.py`:

- `ScriptInfo.__init__`: add a `load_dotenv_defaults: bool = True` parameter. Store it as `self.load_dotenv_defaults = get_load_dotenv(load_dotenv_defaults)` (wrap through `get_load_dotenv`, same as the existing flag pattern).
- `FlaskGroup.make_context`: remove the existing `if get_load_dotenv(self.load_dotenv): load_dotenv()` block. Instead, pass `load_dotenv_defaults=self.load_dotenv` when constructing `ScriptInfo` so loading is deferred to the callback.
- `_env_file_callback`: restructure so the `import dotenv` attempt always runs (not gated on `value is not None`). Only raise `click.BadParameter` for the missing-dotenv case when `value is not None`. Then call `load_dotenv(value, load_defaults=ctx.obj.load_dotenv_defaults)` only when `value is not None or ctx.obj.load_dotenv_defaults` is true — skip the call entirely when both are falsy.
- `load_dotenv` function signature: add `load_defaults: bool = True` parameter. When `load_defaults=False` and no `path` is given (or the path doesn't exist), the function must still return `False` rather than loading default `.env`/`.flaskenv` files.

Files: `src/flask/cli.py`
