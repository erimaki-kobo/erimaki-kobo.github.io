# en/flask-werkzeug-jinja2-removed-name-lookup: how the page is built

Two measurements, both on installed releases from PyPI (Flask 0.12+, Werkzeug 0.14+, Jinja2 2.10+, MarkupSafe 1.0+, ItsDangerous 0.24+):

1. **Names** (run_probes.py -> probe.py, run_msgs.py -> msg_probe.py). Each release is resolved with uv as of the day after its release
   (`--exclude-newer`), installed for CPython 3.9 into its own directory (lib.py: `pk/39/<dist>/<version>/`, no venv; the script gets the
   directories as an argument and puts them on sys.path), every module file is imported, names are listed with dir(), then getattr runs for
   the union of names in every release. msg_probe.py reads the deprecation text from the last release that had a removed name.
2. **Pins** (solve.py -> smoke.py). For every Flask, Jinja2 and Werkzeug release: resolve `dist==V` today, install, run a small application;
   on failure add an upper bound on the distribution the error points at and repeat; at the end drop each bound that is not needed.
   CPython 3.9 and 3.13. `flask` = import + two WSGI requests + the test client, `flask-serve` = without the test client.

```
bash run.sh <empty work dir> <out dir> <published> <today> [style.css]     # about 15 minutes; ends with test_page.js "ALL PASS"
```

To rebuild only the page from the data this page was published with (seconds):

```
mkdir w && tar xJf data.tar.xz -C w          # w/data/: probes/, solve_*.jsonl, requires.json, pypi_*.json
python3 -I build_page.py w/data <repo>/en/flask-werkzeug-jinja2-removed-name-lookup <published> <today>
python3 -I verify.py w/data > expected.json && node test_page.js <repo>/en/flask-werkzeug-jinja2-removed-name-lookup/index.html expected.json
node check_browser.js http://127.0.0.1:PORT      # with the site root served; Playwright
```

- build_page.py asserts every fact the prose names (which release removed what, the replacement text, the pins of the Flask releases the
  text mentions, which releases run as installed). When a new release changes one of them the build stops: fix the prose and the assert together.
- verify.py is an independent reading of the probe files; test_page.js runs the page's script in a stub DOM for every name (9,097), every
  Flask release and 29 hand-written cases.
- notes.json: replacements the code gave no text for ("our note" on the page), and foreign names kept in the table (itsdangerous.json).
- Class members: names defined by a class or its bases in the same package plus attributes its methods assign on self; present if
  hasattr(class) or assigned on self; "cannot tell" (d) when the class defines __getattr__ (Werkzeug 2.3+ Authorization).
- Old sdists (MarkupSafe 0.23/1.0, itsdangerous 0.24) need setuptools from before 2020 to build: lib.py passes
  `--exclude-newer-package setuptools=2020-01-01` when resolving as of a date and retries a failed install with `--exclude-newer 2020-01-01`.
- Rebuild when: a new Flask, Werkzeug, Jinja2, MarkupSafe or ItsDangerous release (the "today" columns move with every dependency release;
  Flask 3.2 is due to remove `flask.__version__`, MarkupSafe 3.1 `markupsafe.__version__`).
- Checked by hand on 2026-12-03: 8 rows of the pin table repeated with pip 26 in ordinary venvs on Python 3.13 (same versions, same outcome);
  the removals in the first paragraph against Flask's changelog and the CHANGES.rst of the Werkzeug 3.1.9, Jinja2 3.1.2, MarkupSafe 3.0.4
  and ItsDangerous 2.2.0 sdists.
