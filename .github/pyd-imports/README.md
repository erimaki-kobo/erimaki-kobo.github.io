# en/pydantic-import-name-version-lookup: how the page is built

fetch.py, names_hist.py, build_data.py, getattr_hist.py and test_data.py come from ../tv-imports. Changes: fetch.py and
pypi_dates.py accept two-part versions (pydantic tags v2.0, v1.8); test_data.py also finds the top-level names in the text
of the migration table and ignores imports inside a def or under TYPE_CHECKING when it checks range edges. mig_hist.py reads
pydantic/_migration.py at each 2.x tag: the moved names still import from the old module (getattr_migration) and are added
to it; the removed names and BaseSettings raise PydanticImportError and go to mig.json for the hints. The tags match the
wheels (blob hashes compared at 1.10.0, 2.0, 2.7.0, 2.14.4). tool.js is read from ../pta-imports.

```
git clone --bare --filter=blob:none https://github.com/pydantic/pydantic pd.git
curl -sS https://pypi.org/pypi/pydantic/json -o pypi.json; python3 -I pypi_dates.py pypi.json > dates.json
python3 -I names_hist.py pd.git dates.json pydantic > h.json
python3 -I getattr_hist.py pd.git h.json pydantic > hga.json
python3 -I mig_hist.py pd.git hga.json > hm.json          # also writes mig.json
python3 -I build_data.py pydantic hm.json dates.json <as-of> out
python3 -I test_data.py pydantic pd.git dates.json hm.json out/pydantic.json pydantic chk.json
python3 -I anchors.py pd.git out/pydantic.json > anchors.json
python3 -I build_page.py out <repo>/en/pydantic-import-name-version-lookup <published> <today> chk.json anchors.json mig.json
node check_browser.js http://127.0.0.1:PORT
```

- Results on 2026-11-25: 59 releases (0.0.2 to 2.14.4), 114 modules, 6,432 module-and-name pairs; 469 module-release
  names added by mig_hist.py; 197 removed names; 1,158 hints. test_data: 7,988 top-level name-release pairs, 443 edges,
  19,496 definitions in 1,219 file versions; anchors.py 19 checks; check_browser 10 lookups x 2 widths, examples, deep link.
- 2026-12-05: names added or removed in a patch release had been dated to the next minor (for example the module
  `pydantic.v1` is in 1.10.15 and later 1.10.x, `AnyWebsocketUrl` in 2.7.1). New step after build_data.py:
  `python3 -I patch_check.py pypi.json names_hist.py pydantic cache/ --min 0.0.2 --upto <latest> --data out/pydantic.json
  --post getattr_hist.py --post mig_hist.py > patch_check.json; python3 -I add_patch.py out/pydantic.json patch_check.json <today>`.
  patch_check.py fetches every final release once from PyPI (the wheel; nothing installed or run, no git) and runs this
  directory's names_hist.py, getattr_hist.py and mig_hist.py, unchanged, on all releases of each minor, with a stand-in
  for fetch.py (and for `git show`) that hands them the files. Read this way, the first release of each of the 58
  minors with more than one release gives exactly the names in pydantic.json (0 differing pairs). add_patch.py keeps a
  patch release only where it differs from the first release of its minor and from pydantic.json. Result: 173 releases
  read; 35 top-level names differ in some patch release (25 of them only in 0.x; the other 10: AnyWebsocketUrl, FtpUrl,
  WebsocketUrl from 2.7.1, GetPydanticSchema and PyObject in 2.0.3, ModelWrapValidatorHandler from 2.10.4,
  PydanticDeprecatedSince212 from 2.12.3, v1 from 1.10.15, sys and warnings from 1.10.24); 1,542 module-and-name pairs
  (28 modules) in all. tool.js (../pta-imports) prints them. The 2026-12-05 page was rebuilt from scratch with the
  commands above (pd.git blobless; names_hist, getattr_hist, mig_hist, build_data reproduced the published pydantic.json
  byte for byte, and build_page with the published tool.js reproduced the published index.html).
  check_browser.js: 13 lookups x 2 widths ALL PASS.
