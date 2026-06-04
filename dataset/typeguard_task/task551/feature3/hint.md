In `check_signature_compatible`, the existing loop already iterates paired positional/keyword-or-positional args and checks things like kind compatibility — add a default-value guard there, right after the `subject_arg is None` check: if the protocol parameter has a default (`parameter.default is not Parameter.empty`) but the subject's corresponding parameter does not, raise `TypeCheckError` with message `f"parameter {protocol_arg.name!r} must have a default value"`.

For keyword-only args, a separate dict of `protocol_kwonlyargs` is built a few lines below — add a loop over those before the `subject_has_varkwargs` check, and for each name present in both dicts apply the same default check with message `f"keyword-only argument {name!r} must have a default value"`.

Both error strings become part of a larger message like `"...does not match protocol because its 'foo' method parameter 'x' must have a default value"`, so the exact wording matters.

File: `src/typeguard/_checkers.py`
