FROM swebench/swesmith.x86_64.pygments_1776_pygments.27649ebb

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/pygments/pygments.git repo && \
    cd repo && \
    git checkout e14392faa7c8ce97b28537bce84be2f014c98f85

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
