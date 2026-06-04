Touch `src/flask/cli.py` in several coordinated places:

- Add a `factory_args: dict[str, t.Any] | None = None` parameter to `ScriptInfo.__init__`, storing it as `self.factory_args = factory_args or {}`. Also add a class-level annotation `factory_args: dict[str, t.Any]` above the docstring.
- Add `**kwargs: t.Any` to `find_best_app`, `find_app_by_string` (name it `**extra_kwargs`), and all three overloads plus the real `locate_app`. Thread those kwargs through: `find_best_app(module, **kwargs)`, `find_app_by_string(module, app_name, **kwargs)`, and inside `find_app_by_string` merge them with the existing positional-call kwargs via `{**kwargs, **extra_kwargs}`. In `ScriptInfo.load_app`, pass `**self.factory_args` on both `locate_app` call sites.
- Add a `_factory_arg_callback` that iterates over the `value` tuple, splits each entry on the first `=`, tries `ast.literal_eval` on the value and falls back to a plain string, then stores the result in `ctx.ensure_object(ScriptInfo).factory_args`. Wire this up as a `click.Option` named `--factory-arg` (multiple=True, is_eager=True, expose_value=False).
- Register `_factory_arg_option` in `FlaskGroup.__init__` alongside the existing `_env_file_option/_app_option/_debug_option`, and call `_factory_arg_option.handle_parse_result(ctx, {}, [])` in `FlaskGroup.parse_args` next to the existing similar calls.
- Integer and boolean values passed as `--factory-arg key=42` must arrive as their native Python types (via `ast.literal_eval`), not as strings.

File: `src/flask/cli.py`
