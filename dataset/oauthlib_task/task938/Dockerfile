FROM swebench/swesmith.x86_64.oauthlib_1776_oauthlib.1fd52536

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/oauthlib/oauthlib.git repo && \
    cd repo && \
    git checkout 396313051665089be29bdeb7435f737023f1c34a

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
