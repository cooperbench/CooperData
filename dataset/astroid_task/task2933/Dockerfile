FROM jyangballin/swesmith.x86_64.pylint-dev_1776_astroid.b114f6b5

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/pylint-dev/astroid.git repo && \
    cd repo && \
    git checkout bdcfeb7d2b66c303a2019740188cfe2175517fce

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
