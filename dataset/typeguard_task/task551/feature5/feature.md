**Title**: Protocol signature compatibility should allow POSITIONAL_OR_KEYWORD to satisfy KEYWORD_ONLY

The signature compatibility check for `Protocol` implementations is currently too restrictive when comparing parameter kinds. Specifically, a subject method that defines a parameter as `POSITIONAL_OR_KEYWORD` (the standard Python default) should be considered compatible with a protocol method that defines that same parameter as `KEYWORD_ONLY`.

The following improvements should be made to the signature validation logic:

- **Parameter Kind Flexibility**: A `POSITIONAL_OR_KEYWORD` parameter in the subject should satisfy a `KEYWORD_ONLY` requirement in the protocol.
- **Mandatory Argument Validation**:
    - If a subject method has mandatory keyword-only arguments that are not present in the protocol, a `TypeCheckError` should be raised.
    - If a subject method has extra mandatory positional-or-keyword arguments not accounted for by the protocol's positional or keyword-only requirements, it should be flagged (e.g., as "too many mandatory positional arguments").
    - Optional parameters (those with default values) in the subject that are missing from the protocol should be ignored and not cause validation failures.
- **Consistent Method Stripping**: The logic that removes the initial `self` or `cls` parameter from instance or class methods should be applied uniformly to both the protocol and the subject signatures before they are compared. A method that declares no parameters at all (for example a callable such as `lambda: None` assigned in the class body) must be compared as having zero parameters instead of failing with an unexpected error; such a method therefore satisfies a protocol method that declares nothing besides `self`.

```python
class MyProtocol(Protocol):
    def foo(self, *, x: int) -> None: ...

class MySubject:
    def foo(self, x: int = 1) -> None: ...

# Should pass: subject's POSITIONAL_OR_KEYWORD 'x' satisfies protocol's KEYWORD_ONLY 'x'
check_type(MySubject(), MyProtocol)

class ExtraMandatorySubject:
    def foo(self, *, x: int, y: int) -> None: ... 

# Should fail: 'y' is a mandatory keyword-only argument not in the protocol
check_type(ExtraMandatorySubject(), MyProtocol)
```

**Files to modify**: src/typeguard/_checkers.py