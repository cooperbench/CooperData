FROM swebench/swesmith.x86_64.pygments_1776_pygments.27649ebb

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/pygments/pygments.git repo && \
    cd repo && \
    git checkout c001c2521f0d1b8fc8db2f2150c3a0a195e36e92

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
