FROM swebench/swesmith.x86_64.andialbrecht_1776_sqlparse.e57923b3

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/andialbrecht/sqlparse.git repo && \
    cd repo && \
    git checkout 617b8f6cd3c55bacf2c80130901508518753f7e1

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
