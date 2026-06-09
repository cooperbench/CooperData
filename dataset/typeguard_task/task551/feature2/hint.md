Touch `check_signature_compatible` in `_checkers.py`, `TypeCheckConfiguration` in `_config.py`, and the `check_type` overloads/implementation in `_functions.py`.

- Add `strict_signature_checks: bool = False` to `TypeCheckConfiguration` (dataclass field) and thread it through `check_type`'s two `@overload` stubs and its real implementation, passing it into the `TypeCheckMemo`-backed config the same way `collection_check_strategy` is handled.
- `check_signature_compatible` needs a `memo: TypeCheckMemo` parameter so it can read `memo.config.strict_signature_checks`; update the single call-site in `check_protocol` accordingly.
- Strip `self` from both `protocol_sig` and `subject_sig` **before** building all the derived lists, then compute positional and keyword-compatible params once from those stripped lists.
- Default-value check (positional): when iterating paired `(protocol_arg, subject_arg)`, if the protocol param has a default but the subject's matching param does not, raise `TypeCheckError` with message `parameter '<name>' must have a default value`.
- Default-value check (keyword-only): after resolving which subject params satisfy protocol keyword-only args, if a protocol kw-only param has a default and the matched subject param does not, raise `TypeCheckError` with message `keyword-only argument '<name>' must have a default value`.
- Extra-positional strict check: in the `protocol_arg is None` branch (subject has more positional args than protocol), if the extra arg has a default and `strict_signature_checks` is on, raise `TypeCheckError("has extra positional arguments")`.
- Extra-keyword strict check: when building the list of extra kw args not in the protocol, include args with defaults if `strict_signature_checks` is on; raise `TypeCheckError` with message `has keyword-only arguments not present in the protocol: <names>` (note: not "mandatory keyword-only arguments").
- A subject `POSITIONAL_OR_KEYWORD` param can satisfy a protocol `KEYWORD_ONLY` requirement — build `subject_kw_compatible_args` from both `KEYWORD_ONLY` and `POSITIONAL_OR_KEYWORD` kinds when checking keyword coverage.

Files: `src/typeguard/_checkers.py`, `src/typeguard/_config.py`, `src/typeguard/_functions.py`
