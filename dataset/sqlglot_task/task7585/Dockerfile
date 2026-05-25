FROM swebench/swesmith.x86_64.tobymao_1776_sqlglot.036601ba

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/tobymao/sqlglot.git repo && \
    cd repo && \
    git checkout b3fa15979866947adbb600ae9b1d24e048997dad

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
