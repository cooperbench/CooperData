FROM jyangballin/swesmith.x86_64.arrow-py_1776_arrow.1d70d009

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/arrow-py/arrow.git repo && \
    cd repo && \
    git checkout 4eb070fd858dc4d167748e498d3be7b0ea01f1cc

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
