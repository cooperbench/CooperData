Add `include_score: bool = False` as a keyword-only argument to `CloseMatch.__init__` (alongside the existing `maxMismatches` kwarg) and store it as `self.include_score`. Then, in `postParse` (the `parseImpl` success branch), right after setting `results["mismatches"]`, conditionally attach `results["score"]`:

- When `include_score` is `True` and `match_string` is non-empty: `score = (len(match_string) - len(mismatches)) / len(match_string)`
- When `include_score` is `True` and `match_string` is empty: `score = 1.0`
- When `include_score` is `False` (default): do not add a `score` key at all

File: `pyparsing/core.py`
