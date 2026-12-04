#!/bin/bash
# usage: install.sh <versions.txt> <pk dir>   (resumable)
while read v date py y; do
  d="$2/$v"
  [ -f "$d/.ok" ] && continue
  rm -rf "$d"
  uv pip install -q --no-deps --python "$py" --target "$d" "tokenizers==$v" --only-binary :all: && touch "$d/.ok" || echo "FAILED $v"
done < "$1"
