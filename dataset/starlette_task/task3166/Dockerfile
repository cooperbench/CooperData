FROM swebench/swesmith.x86_64.encode_1776_starlette.db5063c2

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/encode/starlette.git repo && \
    cd repo && \
    git checkout fb49d243e2082f9bb30b59fd532e6062bbd676b7

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
