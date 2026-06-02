FROM swebench/swesmith.x86_64.pallets_1776_jinja.ada0a9a6

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/pallets/jinja.git repo && \
    cd repo && \
    git checkout a4e2532489f804996be36ae32c25a69298bd1106

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
