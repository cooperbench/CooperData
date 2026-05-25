FROM jyangballin/swesmith.x86_64.arrow-py_1776_arrow.1d70d009

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/arrow-py/arrow.git repo && \
    cd repo && \
    git checkout 8ad64d0c831d95622c42542e43201f61c0d8c4db

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
