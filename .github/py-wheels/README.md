# en/python-version-ml-wheel-lookup: how the page is built

Two data files, both re-made from scratch (nothing is copied by hand):

- `data.json`: for every final release since 2021-10-01 of the packages in `pkgs.txt`, per CPython 3.10 to 3.15 and 3.14t/3.15t,
  whether a Linux x86_64 wheel installs and the glibc it needs (`analyze.py`, from the PyPI JSON API).
- `measured.json`: what the real pip of each interpreter did for the packages in `targets.txt` (`realrun.sh`, `defrun.sh`, `combine.py`).

Run from a scratch directory (not from the repository); about 25 minutes in all, nothing is installed:

```
cp .github/py-wheels/* /tmp/pyw/ && cd /tmp/pyw
python3 -m pip install --break-system-packages -U uv           # 0.13.10 was used
python3 -m uv python install 3.10 3.11 3.12 3.13 3.14 3.15 3.14t 3.15t cpython-3.14.10-linux-x86_64-gnu
for p in 3.10 3.11 3.12 3.13 3.15 3.14t 3.15t; do python3 -m uv venv -q --seed -p $p venv/$p; done
python3 -m uv venv -q --seed -p cpython-3.14.10-linux-x86_64-gnu venv/3.14   # plain "-p 3.14" may pick the free-threaded build
mkdir -p json real deflt
xargs -P 4 -n1 bash fetch.sh < pkgs.txt
python3 -I analyze.py json pkgs.txt data.json
for g in 28 35; do for p in $(cat targets.txt); do for py in 3.10 3.11 3.12 3.13 3.14 3.14t 3.15 3.15t; do for m in free pin; do echo "$p $py $m $g"; done; done; done; done > jobs2.txt
xargs -P 4 -L1 bash realrun.sh < jobs2.txt      # resumable: re-run until all 832 are there (two 10-minute passes)
for p in $(cat targets.txt); do for py in 3.10 3.11 3.12 3.13 3.14 3.14t 3.15 3.15t; do echo "$p $py"; done; done > jobs3.txt
xargs -P 4 -L1 bash defrun.sh < jobs3.txt       # plain pip, sdists allowed, this machine's glibc (2.39 was used)
python3 -I combine.py targets.txt measured.json
python3 -I build_page.py data.json measured.json <repo>/en/python-version-ml-wheel-lookup <today> 2026-11-30
node <repo>/.github/py-wheels/test_page.js <repo>/en/python-version-ml-wheel-lookup
```

`realrun.sh` needs `res2/<pkg>@<py>@pin@<g>.in` only as a fallback for the version; it reads `json/<pkg>.json` first.
`build_page.py` asserts the facts the text states (vLLM 0.34.0 `<3.15`, the numba failure on 3.15, TensorFlow 2.22.0rc1 on 3.14,
transformers 2.3.0 on 3.15t with wheels only, ...). When new releases change one, the build stops: rewrite that sentence, then the assert.

Checks done on 2026-11-30:
- `pip install --dry-run --no-deps --only-binary=:all:` of the newest release of all 65 packages on all 8 interpreters (glibc 2.35 tags)
  agreed with `data.json` in 520 of 520 cells.
- pip and uv agreed in all wheels-only runs except outlines on 3.14 (uv 0.13.10 installs outlines 1.3.3, whose Requires-Python is `<3.14`).
- Do not use one interpreter with `--python-version`: pip evaluates markers such as `python_version >= "3.13"` against the interpreter
  that runs it. And list every `manylinux_2_N` tag: an explicit `--platform manylinux_2_35_x86_64` does not include older tags.

When to rebuild: a new Python (3.16), or a new release of vLLM, PyTorch, TensorFlow, ray or onnxruntime that adds or drops a Python.
