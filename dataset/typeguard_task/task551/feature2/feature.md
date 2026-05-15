**Title**: Protocol signature compatibility improvements and strict mode

When checking if a class or instance matches a `Protocol`, `typeguard` verifies that the method signatures are compatible. This check should be tightened to ensure that default values are respected and to allow for stricter enforcement of argument counts.

A new configuration option `strict_signature_checks` (boolean, defaulting to `False`) should be added to `TypeCheckConfiguration` and as an argument to `check_type()`.

**Default Value Compatibility**
If a method in a `Protocol` defines a default value for a parameter, any implementation of that protocol must also provide a default value for that parameter. 
- If a positional (or positional-or-keyword) parameter has a default in the protocol but not in the subject, a `TypeCheckError` should be raised: `parameter '<name>' must have a default value`.
- If a keyword-only parameter has a default in the protocol but not in the subject, a `TypeCheckError` should be raised: `keyword-only argument '<name>' must have a default value`.

**Strict Signature Checks**
By default, subjects are allowed to have extra parameters not defined in the protocol as long as those parameters have default values. When `strict_signature_checks` is enabled:
- If the subject has extra positional parameters (even with defaults) beyond what the protocol defines, it should raise a `TypeCheckError`: `has extra positional arguments`.
- If the subject has extra keyword-only parameters (even with defaults) not present in the protocol, it should raise a `TypeCheckError`: `has keyword-only arguments not present in the protocol: <names>`.

**Positional vs Keyword-Only**
A keyword-only argument in a protocol can be satisfied by a `POSITIONAL_OR_KEYWORD` argument in the subject, provided it doesn't violate positional argument counts. If a subject uses a positional-or-keyword parameter where the protocol expects keyword-only, and that parameter results in the subject having more positional parameters than the protocol, it should continue to raise `has too many mandatory positional arguments`.

```python
class MyProtocol(Protocol):
    def foo(self, x: int = 1) -> None: ...

class MySubject:
    def foo(self, x: int) -> None: ...

# Should fail because MySubject.foo makes 'x' mandatory
check_type(MySubject(), MyProtocol) 

class ExtraProtocol(Protocol):
    def bar(self) -> None: ...

class ExtraSubject:
    def bar(self, y: int = 2) -> None: ...

# Should pass by default
check_type(ExtraSubject(), ExtraProtocol)
# Should fail with strict_signature_checks=True
check_type(ExtraSubject(), ExtraProtocol, strict_signature_checks=True)
```

**Files to modify**: src/typeguard/_checkers.py, src/typeguard/_config.py, src/typeguard/_functions.py