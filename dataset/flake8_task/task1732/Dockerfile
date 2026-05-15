FROM swebench/swesmith.x86_64.pycqa_1776_flake8.cf1542ce

# Clone the real repo with full git history at the PR's base commit.
WORKDIR /workspace
RUN git clone https://github.com/PyCQA/flake8.git repo && \
    cd repo && \
    git checkout ad1006e8cb4494b496ae301a19d68d1565d06f8e

RUN mkdir -p /patches /etc/cooperdata

COPY env.sh /etc/cooperdata/env.sh
COPY test_cmd /etc/cooperdata/test_cmd
COPY runner.sh /usr/local/bin/runner.sh
RUN chmod +x /usr/local/bin/runner.sh

WORKDIR /workspace/repo
ENTRYPOINT ["/usr/local/bin/runner.sh"]
