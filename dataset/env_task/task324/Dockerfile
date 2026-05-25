FROM jyangballin/swesmith.x86_64.caarlos0_1776_env.56a09d29

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/caarlos0/env.git repo && \
    cd repo && \
    git checkout 3afa723e0d7b225a11e4860b28c30bf5a14b7a6a

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
