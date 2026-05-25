FROM swebench/swesmith.x86_64.cantools_1776_cantools.0c6a7871

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/cantools/cantools.git repo && \
    cd repo && \
    git checkout c54948cb499366676f354434c52b3faf4f38a2b5

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
