FROM swebench/swesmith.x86_64.console-rs_1776_indicatif.dbd26eb1

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/console-rs/indicatif.git repo && \
    cd repo && \
    git checkout 44618a88c4e9da3f355795a7bee9ecdba79c8f5c

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
