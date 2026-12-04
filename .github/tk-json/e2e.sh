#!/bin/bash
# usage: e2e.sh <work dir> ; needs <work>/pk, versions.txt, data.json. Writes <work>/e2e/. About 30 seconds.
set -e
here=$(cd "$(dirname "$0")" && pwd)
w=$1
rm -rf "$w/e2e"; mkdir -p "$w/e2e/loaded" "$w/e2e/snip"
P12=$(uv python find 3.12 2>/dev/null); P8=$(uv python find 3.8 2>/dev/null)
export RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false   # training sums floats in thread order
"$P12" -I "$here/e2e_make.py" "$w/pk/0.23.3" "$w/e2e/files" new > "$w/e2e/make.log" 2>&1
"$P8" -I "$here/e2e_make.py" "$w/pk/0.19.1" "$w/e2e/files" v019 >> "$w/e2e/make.log" 2>&1
"$P8" -I "$here/e2e_make.py" "$w/pk/0.14.1" "$w/e2e/files" v014 >> "$w/e2e/make.log" 2>&1
node "$here/e2e_convert.js" "$here/page.js" "$w/data.json" "$w/e2e/files"
cp "$w/e2e/files/prepend-bytefallback-bpe.json" "$w/e2e/snip/tokenizer.json"
(cd "$w/e2e/snip" && python3 -I "$here/convert_snippet.py")
cp "$w/e2e/snip/tokenizer.old.json" "$w/e2e/files/prepend-bytefallback-bpe@script.json"
while read v date py y; do
  "$(uv python find $py 2>/dev/null)" -I "$here/e2e_load.py" "$w/pk/$v" "$w/e2e/files" "$w/e2e/loaded/$v.json" > "$w/e2e/loaded/$v.log" 2>&1 || { echo "FAILED $v"; exit 1; }
done < "$w/versions.txt"
node "$here/e2e_check.js" "$here/page.js" "$w/data.json" "$w/e2e/files" "$w/e2e/loaded" "$w/e2e/summary.json"
