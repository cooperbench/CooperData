FROM jyangballin/swesmith.x86_64.tweepy_1776_tweepy.91a41c6e

# Upgrade uv if present (SWE-smith x86_64 images can ship an old version
# that fails repos with requires-uv constraints, e.g. pydantic >=0.8.4).
RUN uv self update 2>/dev/null || true

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/tweepy/tweepy.git repo && \
    cd repo && \
    git checkout 7f1baf1ce61251fa01df1395887d0831d15fcf28

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
