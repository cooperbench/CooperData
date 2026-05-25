FROM jyangballin/swesmith.x86_64.arrow-py_1776_arrow.1d70d009

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/arrow-py/arrow.git repo && \
    cd repo && \
    git checkout 1bba2a8007e2d3f0669a37362514e1efbb05f607

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
