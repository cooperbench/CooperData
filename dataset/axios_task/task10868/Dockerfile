FROM swebench/swesmith.x86_64.axios_1776_axios.ef36347f

# Upgrade Node to 20.x for vitest 4 / rolldown compatibility.
# axios 1.16+ pins vitest ^4, which bundles via rolldown, which imports
# util.styleText — added in Node 20.12. The swesmith base ships Node
# 18.20.8, so vitest startup crashes with:
#   SyntaxError: ... 'node:util' does not provide an export named 'styleText'
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y --no-install-recommends nodejs && \
    rm -f /usr/local/bin/node /usr/local/bin/npm /usr/local/bin/npx && \
    ln -sf /usr/bin/node /usr/local/bin/node && \
    ln -sf /usr/bin/npm  /usr/local/bin/npm  && \
    ln -sf /usr/bin/npx  /usr/local/bin/npx  && \
    rm -rf /var/lib/apt/lists/*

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
