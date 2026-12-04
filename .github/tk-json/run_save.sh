#!/bin/bash
# usage: run_save.sh <versions.txt> <pk dir> <out dir>   (resumable; a few seconds per release)
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$3"
while read v date py y; do
  [ -s "$3/$v.json" ] && continue
  "$(uv python find $py 2>/dev/null)" -I "$here/save_probe.py" "$2/$v" "$here/charsmap.json" "$3/tmp-$v" "$3/$v.json.part" > "$3/$v.log" 2>&1 || { echo "FAILED $v"; continue; }
  mv "$3/$v.json.part" "$3/$v.json"; rm -rf "$3/tmp-$v"
done < "$1"
