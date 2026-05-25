**Title**: Support Decimal types in arrow.get()

`arrow.get()` currently supports various types for timestamp parsing, including `int`, `float`, and `str`. However, passing a `decimal.Decimal` instance as the primary argument is not supported.

`arrow.get()` should be updated to accept `decimal.Decimal` objects. When a `Decimal` is passed as the sole positional argument, it should be interpreted as a Unix timestamp. The resulting `Arrow` object should reflect the date and time represented by that timestamp, including fractional seconds (microseconds) if present in the `Decimal` value.

```python
from decimal import Decimal
import arrow

# Should work similarly to passing a float
timestamp = Decimal("1577836800.26843")
result = arrow.get(timestamp)
# result represents 2020-01-01T00:00:00.268430+00:00
```

**Files to modify**: arrow/factory.py