FROM swebench/swesmith.x86_64.pallets_1776_click.fde47b4b

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/pallets/click.git repo && \
    cd repo && \
    git checkout 04ef3a6f473deb2499721a8d11f92a7d2c0912f2

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
