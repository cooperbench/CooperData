"""Shared helpers for language modules.

Language modules are now **data-only**: they declare their profile class
names, PATH export lines, test-file regex, and a fallback test command.
The actual runner.sh is a single universal template in
:mod:`cooperdata.eval.runners`.
"""
