#!/bin/bash
# usage: bash run.sh <empty work dir> <out dir> <published YYYY-MM-DD> <today YYYY-MM-DD>
# Installs every tokenizers release, runs the probes and builds the page. About 6 minutes; every step can be re-run.
set -e
here=$(cd "$(dirname "$0")" && pwd)
w=$1; out=$2
mkdir -p "$w"
uv python install 3.8 3.12
[ -s "$w/versions.txt" ] || python3 -I "$here/make_versions.py" > "$w/versions.txt"
bash "$here/install.sh" "$w/versions.txt" "$w/pk"
bash "$here/run_save.sh" "$w/versions.txt" "$w/pk" "$w/saved"
python3 -I "$here/build_candidates.py" "$w/versions.txt" "$w/saved" "$w/candidates.json"
python3 -I "$here/run_load.py" "$w/versions.txt" "$w/pk" "$w/saved" "$w/candidates.json" "$w/loaded"
bash "$here/run_behave.sh" "$w/versions.txt" "$w/pk" "$w/saved" "$w/behave"
python3 -I "$here/fetch_pins.py" "$w/pypi" "$w/pins.json"
python3 -I "$here/analyze.py" "$w" "$w/data.json"
bash "$here/e2e.sh" "$w" > "$w/e2e.log" 2>&1 || { tail -30 "$w/e2e.log"; exit 1; }
python3 -I "$here/build_page.py" "$w/data.json" "$w/e2e" "$out" "$3" "$4"
python3 -I "$here/verify.py" "$w" > "$w/expected.json"
node "$here/test_page.js" "$out/index.html" "$w/expected.json"
