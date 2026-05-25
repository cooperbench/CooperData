"""Built-in task harnesses.

Each module here registers exactly one task via
:func:`cooperdata.cooperation.registry.register_task`. To add a new
task: drop a new module, decorate its :class:`TaskHarness` subclass,
and add the import to ``registry._autoload``.
"""
