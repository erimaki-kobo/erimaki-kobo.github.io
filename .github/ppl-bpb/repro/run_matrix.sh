#!/bin/bash
# Measure every toy model with llama-perplexity at three context sizes, recompute the same quantity in PyTorch,
# and convert with ppl2bpb.py. Resumable: finished runs are skipped. About 12 minutes on 2 CPU cores.
# usage: run_matrix.sh <llama.cpp dir (built)> <toys dir> <gguf dir> <data dir> <out dir> <path to ppl2bpb.py> <python>
set -u
L=$1; TOYS=$2; G=$3; D=$4; OUT=$5; P2B=$6; PY=$7
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
# the text as llama-perplexity sees it: -f drops one trailing newline
"$PY" -c "import sys;d=open(sys.argv[1],'rb').read();d=d[:-1] if d.endswith(b'\n') else d;open(sys.argv[2],'wb').write(d)" "$D/test.txt" "$OUT/test.stripped.txt"
for k in gpt-2 llama-spm llama-bpe; do
  case $k in gpt-2) BOS=-1;; llama-spm) BOS=1;; llama-bpe) BOS=128000;; esac
  [ -s "$OUT/$k.ids.json" ] || "$L/build/bin/llama-tokenize" -m "$G/$k.gguf" -f "$OUT/test.stripped.txt" --log-disable --ids --no-escape --no-parse-special > "$OUT/$k.ids.json"
  [ -s "$OUT/$k.ids.default.json" ] || "$L/build/bin/llama-tokenize" -m "$G/$k.gguf" -f "$OUT/test.stripped.txt" --log-disable --ids > "$OUT/$k.ids.default.json"
  for c in 512 128 1024; do
    n=$k.c$c
    if ! grep -q "Final estimate" "$OUT/$n.ppl.log" 2>/dev/null; then
      "$L/build/bin/llama-perplexity" -m "$G/$k.gguf" -f "$D/test.txt" -c $c -t 2 > "$OUT/$n.ppl.log" 2>&1
    fi
    ppl=$(grep -o "Final estimate: PPL = [0-9.]*" "$OUT/$n.ppl.log" | grep -o "[0-9.]*$")
    [ -s "$OUT/$n.ref.json" ] || "$PY" "$HERE/torch_ref.py" "$TOYS/$k" "$OUT/$k.ids.json" $c $BOS > "$OUT/$n.ref.json" 2> "$OUT/$n.ref.err"
    [ -s "$OUT/$n.bpb.json" ] || "$PY" "$P2B" --bin-dir "$L/build/bin" -m "$G/$k.gguf" -f "$D/test.txt" -c $c --ppl "$ppl" --json > "$OUT/$n.bpb.json"
    echo "$n ppl=$ppl ref=$("$PY" -c "import json,sys;print('%.4f'%json.load(open(sys.argv[1]))['ppl'])" "$OUT/$n.ref.json") $(grep -o "over [0-9]* chunks" "$OUT/$n.ppl.log")"
  done
done
# a partial run (--chunks 40): the scored part is then a small sample of the text
n=llama-spm.c256.chunks40
grep -q "Final estimate" "$OUT/$n.ppl.log" 2>/dev/null || "$L/build/bin/llama-perplexity" -m "$G/llama-spm.gguf" -f "$D/test.txt" -c 256 --chunks 40 -t 2 > "$OUT/$n.ppl.log" 2>&1
ppl=$(grep -o "Final estimate: PPL = [0-9.]*" "$OUT/$n.ppl.log" | grep -o "[0-9.]*$")
[ -s "$OUT/$n.ref.json" ] || "$PY" "$HERE/torch_ref.py" "$TOYS/llama-spm" "$OUT/llama-spm.ids.json" 256 1 40 > "$OUT/$n.ref.json" 2> "$OUT/$n.ref.err"
[ -s "$OUT/$n.bpb.json" ] || "$PY" "$P2B" --bin-dir "$L/build/bin" -m "$G/llama-spm.gguf" -f "$D/test.txt" -c 256 --chunks 40 --ppl "$ppl" --json > "$OUT/$n.bpb.json"
echo "$n ppl=$ppl"
# --ppl-output-type 1 prints the running average in nats per token (third column)
[ -s "$OUT/type1.log" ] || "$L/build/bin/llama-perplexity" -m "$G/llama-spm.gguf" -f "$D/test.txt" -c 256 --chunks 8 -t 2 --ppl-output-type 1 > "$OUT/type1.log" 2>&1
