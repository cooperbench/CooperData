FROM jyangballin/swesmith.x86_64.caarlos0_1776_env.56a09d29

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/caarlos0/env.git repo && \
    cd repo && \
    git checkout 52e7186e71f67e4259b6f1f8d6a889368f4e3378

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
