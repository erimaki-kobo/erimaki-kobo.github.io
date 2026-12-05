# en/openai-python-import-name-version-lookup: how the page is built

Shared scripts (as in ../lc-imports) plus proxy_hist.py: from 1.2.0, `openai/__init__.py` star-imports
`lib/_old_api.py`, which binds the 0.x names (ChatCompletion, Completion, ...) to placeholders in a loop; proxy_hist reads
its SYMBOLS list at each release and lists the names under "proxies". 0.x lives in `openai/`, 1.x and later in
`src/openai/`, so the two are read separately and merged. tool.js is read from ../pta-imports (window.LOOKUP_PROXY_MSG is
set by the page). A vendored six.py also defines a `_LazyModule`; names_hist only follows the package's own tables.

```
git clone --bare --filter=blob:none https://github.com/openai/openai-python oa.git
curl -sS https://pypi.org/pypi/openai/json -o pypi.json; python3 -I ../tf-imports/pypi_dates.py pypi.json > dates.json
TAG_BELOW=1.0.0 python3 -I names_hist.py oa.git dates.json openai > h0.json
TAG_MIN=1.0.0 python3 -I names_hist.py oa.git dates.json src/openai > h1.json
python3 -I merge_hist.py h0.json h1.json > h.json
python3 -I proxy_hist.py oa.git h.json > h_p.json
python3 -I build_data.py openai h_p.json dates.json <as-of> out
python3 -I test_data.py openai oa.git dates.json h_p.json out/openai.json "openai|1.=src/openai|2.=src/openai|3.=src/openai" chk.json
python3 -I build_page.py out <repo>/en/openai-python-import-name-version-lookup <published> <today> chk.json
node check_browser.js http://127.0.0.1:8765   # the repo served locally; written-by-hand expectations
```

- build_page.py asserts every fact the prose names (OpenAI/AzureOpenAI/AsyncOpenAI 1.0.0, openai.error gone in 1.0.0,
  ChatCompletion 0.27.0 to 0.28.1 and a placeholder from 1.2.0, 15 placeholders, last 0.x release 0.28.1,
  types.beta.VectorStore to types.VectorStore at 1.66.0).
- Only the first release of each minor version (and the newest) is read.
- 2026-12-05: names added or removed in a patch release had been dated to the next minor (for example
  `FineTuningJob` is in 0.27.9, `Omit` in 1.56.2). New step after build_data.py, on the same openai.json:
  `curl -sS https://pypi.org/pypi/openai/json -o pypi_openai.json; python3 -I patch_check.py pypi_openai.json names_hist.py openai cache/
  --min 0.2.6 --upto <latest> --data out/openai.json --post proxy_hist.py > patch_check.json;
  python3 -I add_patch.py out/openai.json patch_check.json <today>`.
  patch_check.py fetches every final release once from PyPI (the wheel; nothing installed or run, no git) and runs this
  directory's names_hist.py and proxy_hist.py, unchanged, on all releases of each minor, with a stand-in for fetch.py
  (and for `git show`) that hands them the files. add_patch.py keeps a patch release only where it differs from the first release of its minor and from what
  openai.json says for it. Each release is compared with the release whose data the lookup uses for it: for 0.11.0,
  which has no git tag (the page reads 0.11 at 0.11.1), that is 0.10.0. Result: 469 releases read; 50 top-level names,
  103 modules and 2,168 module-and-name pairs differ (11 top-level names and 134 pairs only because of 0.11.0). The first release of every minor read from PyPI agrees with openai.json at the top level (0
  differences in 249 minors); the 753 differing pairs below the top level are test modules shipped in 0.x wheels. tool.js (../pta-imports) prints `patch` entries under the range
  and answers an exact patch version from them. The 2026-12-05 page was rebuilt from the published openai.json (unchanged
  build first: identical output) with chk.json taken from the page; test_data.py (needs the git clone) was not rerun.
  check_browser.js: 12 lookups x 2 widths ALL PASS. openai.json grew from 1,223 KB to 1,340 KB ("patch" points into
  "patch_lists"; the same list is stored once).
