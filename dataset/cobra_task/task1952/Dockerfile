FROM swebench/swesmith.x86_64.spf13_1776_cobra.6dec1ae2

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/spf13/cobra.git repo && \
    cd repo && \
    git checkout dcb405a9399ed307eaa0e50f5cb1c290c8979dd4

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
