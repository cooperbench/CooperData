#!/bin/bash
# Build fixed task images on top of the published ones. Usage: build.sh <namespace>
set -e
NS=${1:?namespace, e.g. wenyule2022}
cd "$(dirname "$0")"
for t in flake8:task1618 flake8:task1732 flake8:task1767 flake8:task1985; do
    docker build -q --platform linux/amd64 --build-arg BASE=akhatua/cooperbench-$t -t $NS/cooperbench-$t flake8_pinned_deps
done
for t in tweepy:task2228; do
    docker build -q --platform linux/amd64 --build-arg BASE=akhatua/cooperbench-$t -t $NS/cooperbench-$t testbed_symlink
done
for t in anyhow:task390 anyhow:task436 indicatif:task628; do
    docker build -q --platform linux/amd64 --build-arg BASE=akhatua/cooperbench-$t -t $NS/cooperbench-$t rust_summary
done
for t in axios:task10829 axios:task10868 axios:task7276; do
    docker build -q --platform linux/amd64 --build-arg BASE=akhatua/cooperbench-$t -t $NS/cooperbench-$t axios_node_modules
done
