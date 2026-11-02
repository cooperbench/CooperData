ARG BASE
FROM ${BASE}
RUN mv /usr/local/bin/runner.sh /usr/local/bin/runner.inner.sh
COPY runner_wrapper.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh /usr/local/bin/runner.inner.sh
