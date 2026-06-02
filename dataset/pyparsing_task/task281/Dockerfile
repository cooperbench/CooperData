FROM jyangballin/swesmith.x86_64.pyparsing_1776_pyparsing.533adf47

# Upgrade uv if present (SWE-smith x86_64 images can ship an old version
# that fails repos with requires-uv constraints, e.g. pydantic >=0.8.4).
RUN uv self update 2>/dev/null || true

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/pyparsing/pyparsing.git repo && \
    cd repo && \
    git checkout 2753016857ac796bfda053f7965cf121a85fe932

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
