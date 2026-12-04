#!/bin/bash
# usage: bash run.sh <empty work dir> <out dir for the page> <published YYYY-MM-DD> <today YYYY-MM-DD> [style.css]
# Everything from PyPI to the page: about 15 minutes on 2 cores (the pin searches are most of it). Needs uv, python3 with `packaging`, node.
set -euo pipefail
SRC=$(cd "$(dirname "$0")" && pwd); W=$1; OUT=$(mkdir -p "$2" && cd "$2" && pwd); PUB=$3; TODAY=$4; CSS=${5:-$SRC/../llama-args/style.css}
mkdir -p "$W"; cd "$W"
for p in flask werkzeug jinja2 markupsafe itsdangerous; do curl -sS "https://pypi.org/pypi/$p/json" -o "pypi_$p.json"; done
uv python install 3.9 3.13
for w in flask flask-serve jinja2 werkzeug; do for t in 39 313; do python3 -I "$SRC/solve.py" $w $t . > "solve_${w}_$t.jsonl"; done; done
python3 -I "$SRC/requires.py" > requires.json
python3 -I "$SRC/run_probes.py" . dir probes
python3 -I "$SRC/run_probes.py" . get probes
python3 -I "$SRC/run_msgs.py" . probes
python3 -I "$SRC/build_page.py" . "$OUT" "$PUB" "$TODAY" "$CSS"
python3 -I "$SRC/verify.py" . > expected.json
node "$SRC/test_page.js" "$OUT/index.html" expected.json
