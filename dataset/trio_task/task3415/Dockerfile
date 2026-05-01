FROM swebench/swesmith.x86_64.python-trio_1776_trio.cfbbe2c1

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/python-trio/trio.git repo && \
    cd repo && \
    git checkout 94d7159ae36e0938e0156420ac8dae46b0294b52

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
