In `ArrowFactory.get()` in `arrow/factory.py`, the single-argument dispatch block (the `if arg_count == 1:` branch) needs a new early check: if the argument is a `decimal.Decimal`, convert it to `float` before any of the existing type checks run. Import `Decimal` from the standard library `decimal` module at the top of the file. The conversion to `float` is sufficient — the existing float-handling path then takes care of the rest, including microsecond precision.

File: `arrow/factory.py`
