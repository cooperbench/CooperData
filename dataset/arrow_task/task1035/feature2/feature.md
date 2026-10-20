**Title**: Support bytes, datetime.time, dict and (date, time) inputs in arrow.get()

`ArrowFactory.get()` (and therefore `arrow.get()`) accepts a wide range of inputs, but a few natural forms are still rejected with a `TypeError`. Four additional input forms should be supported, and the `tzinfo=` keyword should keep working with each of them:

- A single `bytes` or `bytearray` argument: it is decoded as UTF-8 and then handled exactly like the equivalent `str` argument (ISO-8601 parsing, `tzinfo=` applied the same way, and the same error for content that cannot be parsed).
- A single `datetime.time` argument: returns the current date at that clock time, i.e. the resulting `Arrow` keeps the `hour`, `minute`, `second` and `microsecond` of the given `time`, in the timezone given by `tzinfo=` when one is provided.
- A single `dict` argument: its items are passed as keyword arguments to the `Arrow` constructor, so the usual `year`/`month`/`day`/`hour`/... keys work and a `'tzinfo'` key is honoured as a timezone expression. A dict that does not supply the fields the constructor requires raises `TypeError`.
- Two arguments, a `date` and a `datetime.time`: they are combined into a single date-time. The result is in the timezone given by `tzinfo=`, defaulting to UTC.

All existing `get()` forms keep their current behaviour, including the `TypeError` raised when a `date` is followed by an argument that is neither a timezone expression nor a `time`.

```python
from datetime import date, time
import arrow

arrow.get(b'2023-01-01')
# <Arrow [2023-01-01T00:00:00+00:00]>
arrow.get(bytearray(b'2023-01-01'), tzinfo='US/Pacific')
# <Arrow [2023-01-01T00:00:00-08:00]>

arrow.get(time(12, 30), tzinfo='US/Pacific')
# <Arrow [202X-XX-XXT12:30:00-08:00]>

arrow.get({'year': 2023, 'month': 1, 'day': 1, 'hour': 12})
# <Arrow [2023-01-01T12:00:00+00:00]>

arrow.get(date(2023, 1, 1), time(12, 30))
# <Arrow [2023-01-01T12:30:00+00:00]>
```

**Files to modify**: arrow/factory.py
