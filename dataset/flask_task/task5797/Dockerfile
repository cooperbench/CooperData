FROM swebench/swesmith.x86_64.pallets_1776_flask.bc098406

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/pallets/flask.git repo && \
    cd repo && \
    git checkout 5addaf833b2e8c7a616f89dd8ad5a44b07d7c000

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
