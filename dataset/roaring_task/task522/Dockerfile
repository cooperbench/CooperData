FROM swebench/swesmith.x86_64.roaringbitmap_1776_roaring.09c46a0a

# Clone the real repo with full git history
WORKDIR /workspace
RUN git clone https://github.com/RoaringBitmap/roaring.git repo && \
    cd repo && \
    git checkout 286ea05c357ecfa6482e2b19afe3d82a14cc5922

# Create patches directory
RUN mkdir -p /patches

# Copy the runner script
COPY runner.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
