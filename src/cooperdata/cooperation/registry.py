"""Registry of :class:`TaskHarness` subclasses keyed by task name."""
from __future__ import annotations

import importlib
import os
from typing import Callable, TypeVar

from cooperdata.cooperation.harness import TaskHarness

H = TypeVar("H", bound=type[TaskHarness])

_REGISTRY: dict[str, type[TaskHarness]] = {}


def register_task(name: str) -> Callable[[H], H]:
    """Decorator: register a :class:`TaskHarness` subclass under ``name``.

    The harness's ``task_name`` attribute is set to ``name`` for
    convenience, so subclasses don't have to repeat themselves.
    """

    def decorator(cls: H) -> H:
        if name in _REGISTRY:
            raise ValueError(f"task '{name}' already registered")
        if not isinstance(cls, type) or not issubclass(cls, TaskHarness):
            raise TypeError(f"register_task expects a TaskHarness subclass, got {cls!r}")
        cls.task_name = name
        _REGISTRY[name] = cls
        return cls

    return decorator


def get_task_harness(name: str, **kwargs) -> TaskHarness:
    """Instantiate the harness registered under ``name``.

    Extra kwargs are forwarded to the harness constructor — useful for
    passing per-task config (alphabet sizes, difficulty knobs).
    """
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY)) or "<none>"
        raise ValueError(f"unknown task '{name}'. Registered: {available}")
    return _REGISTRY[name](**kwargs)


def list_tasks() -> list[str]:
    return sorted(_REGISTRY)


def _autoload() -> None:
    """Import built-in tasks so their @register_task fires.

    External tasks: set ``COOPERDATA_EXTERNAL_TASKS`` to a comma-
    separated list of import paths.
    """
    for mod in (
        "cooperdata.cooperation.tasks.asym_grid",
        "cooperdata.cooperation.tasks.name_game",
        # "cooperdata.cooperation.tasks.marble_db",
        # "cooperdata.cooperation.tasks.agent_collab_bench",
        # "cooperdata.cooperation.tasks.collab_overcooked",
    ):
        try:
            importlib.import_module(mod)
        except ImportError:
            pass

    extra = os.getenv("COOPERDATA_EXTERNAL_TASKS", "")
    for path in (p.strip() for p in extra.split(",") if p.strip()):
        try:
            importlib.import_module(path)
        except ImportError as e:
            import warnings
            warnings.warn(f"Could not import external task '{path}': {e}", stacklevel=2)


_autoload()
