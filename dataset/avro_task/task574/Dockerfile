FROM swebench/swesmith.x86_64.hamba_1776_avro.ec06b38c

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/hamba/avro.git repo && \
    cd repo && \
    git checkout 07e49cbb5ae71bd46983dd7f173d67891fefcd97

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
