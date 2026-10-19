# flake8 tasks: class 1 fix (/testbed -> /workspace/repo) plus install the pyflakes /
# pycodestyle / mccabe versions that the base commit's setup.cfg pins. The SWE-smith image
# ships one set of versions (pyflakes 3.2, pycodestyle 2.12) for every flake8 commit, which
# breaks tests that enumerate pyflakes messages.
ARG BASE
FROM ${BASE}
RUN rm -rf /testbed && ln -s /workspace/repo /testbed
COPY install_pinned.sh /tmp/install_pinned.sh
RUN bash /tmp/install_pinned.sh && rm /tmp/install_pinned.sh
