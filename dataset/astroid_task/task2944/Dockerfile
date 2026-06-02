FROM swebench/swesmith.x86_64.pylint-dev_1776_astroid.b114f6b5

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/pylint-dev/astroid.git repo && \
    cd repo && \
    git checkout 5378624340bc63606931b0e68a5ca997d4584d8b

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
