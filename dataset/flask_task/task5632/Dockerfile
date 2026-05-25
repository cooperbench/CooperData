FROM jyangballin/swesmith.x86_64.pallets_1776_flask.bc098406

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/pallets/flask.git repo && \
    cd repo && \
    git checkout 7522c4bcdb10449dc919e0ffbdebb92fe66822b5

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
