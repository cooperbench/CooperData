Modify the `CloseMatch` class in `pyparsing/core.py`. Add two new keyword-only parameters to `__init__`: `similarity_func: Callable[[str, str], float] = None` and `min_similarity: float = 0.7`, storing both as instance attributes alongside the existing ones.

In `parseImpl`, branch on whether `self.similarity_func` is set. When it is, call it with `(candidate, match_string)` and check if the score is `>= self.min_similarity` — on success, return a `ParseResults` with `results["mismatches"] = []` and `results["original"] = match_string`. When `similarity_func` is `None`, keep the existing mismatch-counting logic unchanged. The `Callable` type is already imported in the file.

File: `pyparsing/core.py`
