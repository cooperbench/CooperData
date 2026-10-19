#!/bin/bash
set -e
source /etc/cooperdata/env.sh
cd /workspace/repo
reqs=$(python -c '
import configparser
c = configparser.ConfigParser(); c.read("setup.cfg")
names = ("pyflakes", "pycodestyle", "mccabe")
print(" ".join(l.strip() for l in c["options"]["install_requires"].splitlines()
               if l.strip() and l.strip().split(">")[0].split("<")[0].split("=")[0] in names))
')
echo "installing: $reqs"
pip install -q --no-deps $reqs
pip show pyflakes pycodestyle mccabe | grep -E "^(Name|Version)"
