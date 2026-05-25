FROM swebench/swesmith.x86_64.sqlfluff_1776_sqlfluff.50a1c4b6

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/sqlfluff/sqlfluff.git repo && \
    cd repo && \
    git checkout f32ab9fb717de65d3e6e67571aed522b55c1d617

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
