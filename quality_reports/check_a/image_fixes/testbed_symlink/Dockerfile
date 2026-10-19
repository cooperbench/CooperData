# Class 1 fix: the SWE-smith base image installs the package in editable mode from /testbed,
# but patches are applied to /workspace/repo, so pytest imported unpatched code.
# Point /testbed at the patched checkout; the existing editable install then resolves there.
ARG BASE
FROM ${BASE}
RUN rm -rf /testbed && ln -s /workspace/repo /testbed
