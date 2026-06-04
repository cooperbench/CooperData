Add a `strip_whitespace` keyword-only parameter to `Literal.__init__` in `pyparsing/core.py`. Store it as `self.strip_whitespace`, then in `parseImpl` return `self.match.strip()` instead of `self.match` when the flag is set. Two structural details to get right:

- The single-character optimization that swaps `self.__class__` to `_SingleCharLiteral` must be skipped when `strip_whitespace=True` — otherwise single-char literals bypass the `parseImpl` that does the stripping.
- `strip_whitespace` must remain keyword-only (it sits after the `*` in the signature), so passing it positionally should raise `TypeError`.
- A single-character literal with `strip_whitespace=True` (e.g. `Literal(" ", strip_whitespace=True)`) must still return the stripped value (empty string for a space), and its `type()` must remain `pp.Literal`, not `_SingleCharLiteral`.

File: `pyparsing/core.py`
