FROM swebench/swesmith.x86_64.rust-lang_1776_log.3aa1359e

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/rust-lang/log.git repo && \
    cd repo && \
    git checkout 4597769adc168d5bd137472bf58aa916d35145da

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
