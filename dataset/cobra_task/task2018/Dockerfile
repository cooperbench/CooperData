FROM swebench/swesmith.x86_64.spf13_1776_cobra.6dec1ae2

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/spf13/cobra.git repo && \
    cd repo && \
    git checkout 48cea5c87b5299b68c3f5b7f2c67ea948717276f

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
