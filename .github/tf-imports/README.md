# en/transformers-import-name-version-lookup: how the page is built

Nothing from transformers is installed, imported or run; the release tags are read as text with `ast`.

```
git clone --bare --filter=blob:none https://github.com/huggingface/transformers tf.git      # 5 s, 80 MB; grows to ~130 MB
curl -sS https://pypi.org/pypi/transformers/json -o pypi.json
python3 -I .github/tf-imports/pypi_dates.py pypi.json > tf_pypi.json                         # dates, yanked releases
python3 -I .github/tf-imports/names_hist.py tf.git tf_pypi.json > names_hist.json            # ~1.5 min
python3 -I .github/tf-imports/test_data.py tf.git names_hist.json checks.json                # second reading; ~1 min
# which versions of other libraries import a removed name (downstream_hist.py here is the 2026-11-18 copy; clones and dates as in ../hub-imports/README.md)
export TARGET_MODS=transformers:top,transformers.utils:utils,transformers.file_utils:file_utils
for spec in "diffusers src/diffusers" "sentence-transformers sentence_transformers" "peft src/peft" "accelerate src/accelerate" "optimum optimum" "trl trl"; do
  set -- $spec; python3 -I .github/tf-imports/downstream_hist.py $1.git dates_$1.json $2 > ds_$1.json; done
python3 -I .github/tf-imports/build_data.py names_hist.json tf_pypi.json <today> diffusers=ds_diffusers.json sentence-transformers=ds_sentence-transformers.json \
  peft=ds_peft.json accelerate=ds_accelerate.json optimum=ds_optimum.json trl=ds_trl.json > data.json
python3 -I .github/tf-imports/test_users.py data.json checks.json diffusers=diffusers.git:src/diffusers:ds_diffusers.json ...   # lib=<clone>:<package dir>:<ds json>, all six
python3 -I .github/tf-imports/build_page.py data.json en/transformers-import-name-version-lookup <published> <today> checks.json
python3 -m http.server 8771 &   # repository root
node .github/tf-imports/check_browser.js http://127.0.0.1:8771        # LATEST_RELEASE=x.y.z when the newest release changed
```

- `names_hist.py` reads the first release of every minor version that pip can install (not yanked) plus the newest release:
  eager `__init__.py` up to 4.1.x, `_import_structure` from 4.2.0, plus the `__all__` of every file under `models/` where
  `__init__.py` calls `define_import_structure` (4.52.1 on). For 5.x it records which alias rules `_LazyModule.__getattr__`
  has and the `SLOW_TO_FAST_CONVERTERS` table. It asserts that the method looks at no name ending other than the four it
  knows; if upstream adds a rule, the build stops there and the rule has to be modelled in `build_data.py` (`alias_target`).
- `build_page.py` asserts the facts the prose names (AdamW 2.0.0-4.49.x, the agents gone in 4.52.1, 24 names gone in 5.20.0,
  the alias of BertTokenizerFast ...). A release that changes one stops the build; read the release and fix the prose.
  The replacements in `HINTS` are quoted from the deprecation message in the last release that had the name
  (`git show vX:src/transformers/<file> | grep -n deprecat`). Add one only with such a message.
- If the newest release is a patch of an already listed minor, `build_data.py` stops; nothing to rebuild.
- `verify_installed.py` compares the reading with an installed package (`pip install --target`). It could not be run in the
  chat container on 2026-11-17 (running the installed package was refused), so the page says "nothing was installed".
  Running it on a machine that allows it would be the stronger check, especially for the 5.x alias rules.
- Results on 2026-11-17: 100 releases (2.0.0 to 5.23.0), 5,893 top-level names; test_data: 80 lazy releases, no mirrored name
  missing, `__all__` 4,932 files identical, 19 anchors; check_browser: 30 lookups x 2 widths.
- 2026-11-18: added "users" (44 runs over 38 names, all confirmed by plain-text search; check_browser 34 lookups x 2 widths). No
  "which transformers does library X need" table on purpose: diffusers and optimum load most files on demand, so the range
  computed from all files contradicts itself there (a file needing >= 5.0.0 next to one needing < 5.0.0).
- 2026-12-05: rebuilt for 5.24.0, 5.25.0 and 5.26.0: 103 releases, 6,043 top-level names (150 new, none dropped from the data);
  test_data: 83 lazy releases, no mirrored name missing, `__all__` 5,068 files identical, 19 anchors; users 44 runs confirmed;
  check_browser 34 lookups x 2 widths with LATEST_RELEASE=5.26.0. `downstream_hist.py` is now a copy in this directory, as it was
  on 2026-11-18. The one in ../hub-imports has counted, since 2026-11-25, every import under an `if` that mentions "version" or
  "available" as soft; with it this page loses 2 names and 4 ranges without any new upstream release (optimum's `cached_path`
  and `hf_bucket_url` under `if transformers < 4.22`, `TFPreTrainedModel` under `if is_tf_available()`, and diffusers'
  `FLAX_WEIGHTS_NAME` under `if is_transformers_available()`, which does run when transformers is installed). Not decided
  yet which of those rows should stay; until then the page keeps the 2026-11-18 reading. The "Updated" note in the meta line
  keeps its own date (2026-11-18); the data date and dateModified follow the rebuild.
- 2026-12-05 (later, on top of the rebuild above): names added or removed in a patch release had been dated to the next
  minor (for example `Glm4Model` is in 4.51.3, `Wav2Vec2ForCTC` in 4.3.1). New step after build_data.py: `python3 -I
  patch_check.py pypi.json names_hist.py data.json cache/ > patch_check.json; python3 -I add_patch.py data.json
  patch_check.json`. patch_check.py fetches every final release once from PyPI (the smallest wheel; nothing installed or
  run, no git) and runs this directory's names_hist.py, unchanged, on one release at a time: its git calls are answered
  from the files of the wheel (files under models/ are cached as their first `__all__` statement only, which is all
  names_hist.py reads there). Read this way, the first release of each of the 103 minors gives exactly the top-level,
  utils and file_utils names of data.json (0 differences). Result: 245 releases read (2.0.0 to 5.26.0); 103 names differ
  in some patch release (93 top level, 48 of them after 3.x; 3 utils; 7 file_utils); 5.24.1 and 5.25.1 add none. A patch
  release is listed only where it also differs from what data.json answers for it. tool.js prints `patch` under the range
  and answers an exact patch version from it; names that only patch releases have are shown as such. The 5.x alias rules
  and the six libraries were not read patch by patch. Built on the data.json of the rebuild above (unchanged build first:
  identical output) with checks.json taken from that page; test_data.py was not rerun. check_browser.js with
  LATEST_RELEASE=5.26.0: 21 lookups x 2 widths ALL PASS.
