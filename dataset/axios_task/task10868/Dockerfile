FROM swebench/swesmith.x86_64.axios_1776_axios.ef36347f

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/axios/axios.git repo && \
    cd repo && \
    git checkout 44f0c5bf73c45df6009365141faa394d73596bd7

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
