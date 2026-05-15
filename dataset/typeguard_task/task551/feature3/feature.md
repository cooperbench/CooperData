**Title**: Protocol signature checking should enforce default values

`typeguard` currently validates that a class matches a `Protocol` by checking method signatures, but it does not verify the presence of default values. If a `Protocol` defines a method where an argument has a default value, the implementing class must also provide a default value for that argument to be considered compatible.

When performing protocol checks, the signature of the subject's methods should be compared against the protocol's methods. If a parameter in the protocol method has a default value, but the corresponding parameter in the subject's method does not, a `TypeCheckError` should be raised. This validation must apply to both standard (positional-or-keyword) parameters and keyword-only parameters.

```python
from typing import Protocol
from typeguard import check_type

class MyProtocol(Protocol):
    def method(self, x: int = 1) -> None: ...

class MySubject:
    def method(self, x: int) -> None: ...

# This should now raise TypeCheckError because MySubject.method 
# is missing the default value defined in the protocol.
check_type(MySubject(), MyProtocol)
```

The error message should clearly identify the parameter that is missing the required default value.

**Files to modify**: src/typeguard/_checkers.py