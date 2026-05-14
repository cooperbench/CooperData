FROM jyangballin/swesmith.x86_64.pylint-dev_1776_astroid.b114f6b5

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/pylint-dev/astroid.git repo && \
    cd repo && \
    git checkout 605474814d9a95ed2f66f0f2378b475dd0fc5172

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
