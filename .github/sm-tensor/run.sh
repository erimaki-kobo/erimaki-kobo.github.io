#!/bin/bash
# bash run.sh <work dir> [YYYY-MM-DD published] [YYYY-MM-DD modified]
# Clones llama.cpp (history since 2026-04-01 is enough: -sm tensor was added on 2026-04-09), reads the
# history, builds the page into <work dir>/page and checks it. About 3 minutes.
set -euo pipefail
W=$(realpath "$1"); PUB=${2:-2026-11-30}; MOD=${3:-$PUB}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W"
if [ ! -d "$W/llama.cpp/.git" ]; then
  git clone -q --shallow-since=2026-04-01 --single-branch https://github.com/ggml-org/llama.cpp "$W/llama.cpp"
else
  git -C "$W/llama.cpp" fetch -q --tags origin master
fi
python3 "$HERE/extract.py" "$W/llama.cpp" "$W/hist.json"
python3 "$HERE/build_page.py" "$W/hist.json" "$W/page" "$PUB" "$MOD"
python3 "$HERE/validate.py" "$W/llama.cpp" "$W/page/data.json" "$W/expected.json"
node "$HERE/test_page.js" "$W/page" "$W/expected.json" | tail -1
node "$HERE/check_browser.js" "$W/page"
