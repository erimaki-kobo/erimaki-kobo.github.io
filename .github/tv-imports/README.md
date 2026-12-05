# en/torchvision-import-name-version-lookup: how the page is built

fetch.py, names_hist.py, build_data.py, getattr_hist.py and test_data.py come from ../fa-imports (test_data.py skips the
files fb_fix.py removed); wheel_repo.py from ../li-imports (falls back to old CPython wheels). The data is read from the
PyPI wheels (first release of every minor, plus the latest; they match the git tags except version.py and a prototype
package in 0.16.0 and 0.22.0). fb_fix.py drops what torchvision 0.26+ imports from pytorch.vision.fb (Meta-internal, not on
PyPI): names inside try/except ImportError, and io.video from 0.28.0, which imports it at module level. torch_pins.py
reads the torch requirement of every release's wheel. tool.js is read from ../pta-imports. wheels.json has the wheel
file names and sha256.

```
curl -sS https://pypi.org/pypi/torchvision/json -o pypi.json; python3 -I ../tf-imports/pypi_dates.py pypi.json > dates.json
python3 -I wheel_repo.py pypi.json torchvision 0.3.0 - whl.git > wheels.json
python3 -I names_hist.py whl.git dates.json torchvision > hw.json
python3 -I getattr_hist.py whl.git hw.json torchvision > hw_ga.json; python3 -I fb_fix.py whl.git hw_ga.json > hw_fx.json
python3 -I build_data.py torchvision hw_fx.json dates.json <as-of> out
python3 -I test_data.py torchvision whl.git dates.json hw_fx.json out/torchvision.json torchvision chk.json
python3 -I anchors.py pypi.json out/torchvision.json > anchors.json; python3 -I torch_pins.py pypi.json > torch_pins.json
python3 -I build_page.py out <repo>/en/torchvision-import-name-version-lookup <published> <today> chk.json anchors.json torch_pins.json
node check_browser.js http://127.0.0.1:PORT
```

- Results on 2026-11-25: 28 releases (0.3.0 to 0.29.2; 0.11.0 and 0.15.0 are yanked), 252 modules (69 gone), 7,344
  module-and-name pairs, 73 hints. test_data: 652 top-level name-release pairs, 14,932 definitions in 1,706 file versions
  (3 skipped by fb_fix); anchors.py 19 checks; torch pins for 51 releases; check_browser 10 lookups x 2 widths, examples,
  deep link.
- 2026-12-05: names added or removed in a patch release had been dated to the next minor (for example
  `set_video_backend` is in 0.4.2; the prototype package of the 0.16.0 wheel is not in 0.16.1 and 0.16.2). New step after
  build_data.py: `python3 -I patch_check.py pypi.json names_hist.py torchvision cache/ --min 0.3.0 --upto <latest> --data
  out/torchvision.json --post getattr_hist.py --post fb_fix.py --range --wheel-match x86_64 > patch_check.json; python3 -I
  add_patch.py out/torchvision.json patch_check.json <today>`. The torchvision/**/*.py of one x86_64 wheel per release
  are read by HTTP range requests (nothing installed or run, no git); names_hist.py, getattr_hist.py and fb_fix.py run
  unchanged with a stand-in for fetch.py and for their `git show` / `git grep -l` calls. Read this way, the first release
  of each of the 27 minors with a wheel gives exactly the names in torchvision.json. Result: 51 releases read; 5
  top-level names, 55 modules and 1,392 module-and-name pairs differ (most are the prototype package in 0.16.1-0.16.2).
  build_page.py: the torch pins of one minor were ordered by set order when two pins share a version (">=2.14.0" and
  "==2.14.0" for 0.29), which depends on Python's hash seed; they are now ordered ">=" first, which is what the published
  page has. The page was rebuilt from scratch (wheel_repo, names_hist, getattr_hist, fb_fix, build_data reproduced the
  published torchvision.json byte for byte; build_page with PYTHONHASHSEED=1 reproduced the published index.html; the
  new build adds only the newer ../pta-imports/tool.js and the changes above; chk.json taken from the page, with
  CHK_FB_SKIPPED 3 from this README). check_browser.js: 12 lookups x 2 widths ALL PASS.
