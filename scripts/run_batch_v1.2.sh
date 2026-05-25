#!/bin/bash
# Batch task generation across 40 repos, 4 languages.
# Run with: nohup scripts/run_batch_v1.2.sh > logs/batch_master.log 2>&1 &

set -uo pipefail
cd "$(dirname "$0")/.."

REPOS=(
  # Python (10)
  pylint-dev/astroid
  encode/starlette
  cantools/cantools
  pygments/pygments
  sqlfluff/sqlfluff
  seperman/deepdiff
  oauthlib/oauthlib
  paramiko/paramiko
  tobymao/sqlglot
  python-trio/trio
  # Go (10)
  blevesearch/bleve
  RoaringBitmap/roaring
  ariga/atlas
  hamba/avro
  mgechev/revive
  go-gorm/gorm
  junegunn/fzf
  charmbracelet/bubbletea
  go-sql-driver/mysql
  allegro/bigcache
  # JS (10)
  josdejong/mathjs
  Automattic/mongoose
  foliojs/pdfkit
  caolan/async
  enzymejs/enzyme
  nock/nock
  redux-saga/redux-saga
  websockets/ws
  svg/svgo
  mochajs/mocha
  # Rust (10)
  chronotope/chrono
  BurntSushi/ripgrep
  image-rs/image
  clap-rs/clap
  serde-rs/json
  rust-itertools/itertools
  rayon-rs/rayon
  servo/html5ever
  hyperium/hyper
  mozilla/sccache
)

LOGDIR="logs/batch_v1.2_$(date -u +%Y%m%d_%H%M%S)"
mkdir -p "$LOGDIR"
MASTER="$LOGDIR/master.log"

ts() { date -u +%H:%M:%S; }

run_one() {
  local repo="$1"
  local safe="${repo//\//_}"
  local log="$LOGDIR/${safe}.log"

  echo "[$(ts)] START   $repo" >> "$MASTER"

  # Stage 0: convert SWE-smith image -> cooperdata base.
  if ! uv run python -m cooperdata.generation.ingest.convert_swesmith base --repo "$repo" >> "$log" 2>&1; then
    echo "[$(ts)] FAIL_BASE $repo (see $log)" >> "$MASTER"
    return 1
  fi

  # Stages 1-5: collect, filter, seed, generate, combine. Skip baseline.
  if ! uv run python -m cooperdata.generation.pipeline \
        --repo "$repo" --max-pulls 1000 \
        --max-tasks 2 --target-features 3 --max-features 4 \
        --concurrency 8 --skip-baseline \
        >> "$log" 2>&1; then
    echo "[$(ts)] FAIL_PIPE $repo (see $log)" >> "$MASTER"
    return 1
  fi

  echo "[$(ts)] DONE    $repo" >> "$MASTER"
}
export -f run_one ts
export LOGDIR MASTER

echo "[$(ts)] BATCH_START   ${#REPOS[@]} repos, parallelism=6, --concurrency 8" >> "$MASTER"
printf '%s\n' "${REPOS[@]}" | xargs -P 6 -n 1 -I {} bash -c 'run_one "$@"' _ {}
echo "[$(ts)] BATCH_END" >> "$MASTER"
