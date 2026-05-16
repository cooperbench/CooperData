FROM swebench/swesmith.x86_64.antchfx_1776_xpath.8d50c252

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/antchfx/xpath.git repo && \
    cd repo && \
    git checkout 79952826f8ad1bee7d396bf35c516397f335017b

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
