FROM jyangballin/swesmith.x86_64.gin-gonic_1776_gin.3c12d2a8

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/gin-gonic/gin.git repo && \
    cd repo && \
    git checkout 26c3a628655cad2388380cb8102d6ce7d4875f3b

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
