#!/bin/bash
# usage: run_behave.sh <versions.txt> <pk dir> <saved dir> <out dir>
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$4"
while read v date py y; do
  "$(uv python find $py 2>/dev/null)" -I "$here/behave_probe.py" "$2/$v" "$3/$v.json" "$4/$v.json" > "$4/$v.log" 2>&1 || echo "FAILED $v"
done < "$1"
