FROM swebench/swesmith.x86_64.andialbrecht_1776_sqlparse.e57923b3

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/andialbrecht/sqlparse.git repo && \
    cd repo && \
    git checkout b97387ceab38ea724cb715f8a43050b1693d1d36

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
