FROM jyangballin/swesmith.x86_64.gin-gonic_1776_gin.3c12d2a8

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/gin-gonic/gin.git repo && \
    cd repo && \
    git checkout 3ab698dc5110af1977d57226e4995c57dd34c233

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
