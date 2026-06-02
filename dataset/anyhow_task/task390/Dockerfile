FROM jyangballin/swesmith.x86_64.dtolnay_1776_anyhow.2c0bda4c

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/dtolnay/anyhow.git repo && \
    cd repo && \
    git checkout 6c52daaa79eb22279248d80bebedc6c14bbb84ec

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
