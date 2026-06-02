**Title**: arrow.fromtimestamp() should default to UTC

Currently, `arrow.fromtimestamp()` defaults to the system's local timezone when the `tzinfo` argument is omitted or set to `None`. This behavior can lead to inconsistent results and bugs when code is moved between environments with different local time configurations.

The default behavior should be changed to use UTC. When `tzinfo` is not provided, the resulting `Arrow` instance should be localized to UTC instead of the local timezone.

```python
# Previously (assuming local time is EST):
# arrow.fromtimestamp(0) 
# <Arrow [1969-12-31T19:00:00-05:00]>

# Should now default to UTC:
# arrow.fromtimestamp(0)
# <Arrow [1970-01-01T00:00:00+00:00]>
```

Explicitly passing a `tzinfo` object or a timezone string should continue to work as expected, overriding this new default.

**Files to modify**: arrow/arrow.py