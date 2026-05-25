FROM jyangballin/swesmith.x86_64.agronholm_1776_typeguard.b6a7e438

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/agronholm/typeguard.git repo && \
    cd repo && \
    git checkout 740c1d1d8b73239f695a85ec123bebef72f43edd

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
