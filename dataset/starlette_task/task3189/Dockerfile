FROM swebench/swesmith.x86_64.encode_1776_starlette.db5063c2

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/encode/starlette.git repo && \
    cd repo && \
    git checkout a0bcc26612c9c344737cd59fb4ef847326adf37a

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
