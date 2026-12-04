# en/tokenizers-json-min-version-lookup: how the page is built

Everything on the page comes from running the tokenizers wheels from PyPI (0.8.0, the first release with tokenizer.json, to the newest),
nothing is copied by hand.

```
bash run.sh <empty work dir> <out dir> <published YYYY-MM-DD> <today YYYY-MM-DD>     # ends with test_page.js "ALL PASS"
node check_browser.js <out dir>/index.html                                           # Playwright, 375 and 1280 px
```

About 1 minute when uv has the wheels cached, about 6 minutes cold (46 small wheels, 252 PyPI requests). Needs uv, node, network to pypi.org.
Every step skips what is already done, so run.sh can be re-run after an interruption.

What the steps do:

1. `make_versions.py`, `install.sh`: each final release into `<work>/pk/<version>/` (`uv pip install --target`, CPython 3.8 up to 0.20.3, 3.12 after).
2. `save_probe.py` (via `run_save.sh`): in each release, build every component the Python API offers and record the JSON it writes.
3. `build_candidates.py`: the distinct forms, plus one-field variants and hand-made broken files.
4. `load_probe.py` (via `run_load.py`): `Tokenizer.from_str` of every form in every release; result, message, the section the reported
   position belongs to, and the fields the release does not write back. 0.8.x aborts the interpreter on two files; run_load.py restarts.
5. `behave_probe.py`: small tokenizers that show a skipped field changing the tokens, and the Metaspace repair.
6. `fetch_pins.py`: the tokenizers requirement of every final transformers release (PyPI JSON).
7. `analyze.py` -> `data.json` (`sigs.py` is the signature of a component; `page.js` has the same function).
8. `e2e.sh`: eight tokenizers built and saved with 0.23.3 / 0.19.1 / 0.14.1 (`e2e_make.py`), five files repaired with the page's own code
   (`e2e_convert.js`) and with `convert_snippet.py` (the script printed on the page), all loaded in every release (`e2e_load.py`),
   and the page's verdict and predicted message compared with what happened (`e2e_check.js` -> `e2e/summary.json`).
9. `build_page.py`: index.html (style.css and page.js inlined) and data.json. It asserts every release number the prose states.
10. `verify.py` + `test_page.js`: the page's script in a stub DOM against every form x release (18,906), messages character for character.

When to rebuild: a new tokenizers release (1.0.0 has release candidates as of 2026-12-04; a final release will add a column and probably
new forms), or a transformers release that changes its tokenizers requirement. When the build stops at an assert, a stated fact changed:
fix the sentence and the assert together. New component classes need a recipe in `save_probe.py` (compare `classes` in saved/<v>.json).

Known limits, also stated on the page: the trained example files differ slightly from run to run (the trainers iterate hash maps), the
numbers in the text do not; the page does not compile regexes or decode Precompiled blobs; no files from the Hub were used
(huggingface.co was not reachable from the build machine); `charsmap.json` is the nmt_nfkc charsmap from a model trained with
sentencepiece 0.2.3, used only as a valid Precompiled value.

Checked by hand on 2026-12-04: tokenizers 0.19.1 in an ordinary venv gave `untagged enum ModelWrapper at line 1020 column 3` for the
1,021-line byte-level BPE file, as the page predicts, and loaded the converted file; `uv pip compile` resolved transformers 4.44.2 to
tokenizers 0.19.1, 4.45.0 to 0.20.3, 4.39.3 to 0.15.2, 4.22.2 to 0.12.1; the changes cited under Sources were looked up in a clone of
huggingface/tokenizers and are first contained in the release tags named there.
