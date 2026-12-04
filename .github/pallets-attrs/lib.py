"""Shared helpers: resolve a requirement set with uv, install each pinned distribution once into its own directory
(pk/<python tag>/<dist>/<version>/), and run a script with exactly those directories on sys.path.
The work directory is the current directory. Python interpreters: PY["39"], PY["313"] (found with `uv python find`)."""
import json, os, re, subprocess, sys
from pathlib import Path

DISTS = ["flask", "werkzeug", "jinja2", "markupsafe", "itsdangerous", "click"]
PY = {}


def py(tag):
    if tag not in PY:
        PY[tag] = subprocess.run(["uv", "python", "find", tag[0] + "." + tag[1:]], capture_output=True, text=True, check=True).stdout.strip()
    return PY[tag]


def norm(n):
    return re.sub(r"[-_.]+", "-", n).lower()


_cache = {}
def resolve(reqs, tag, exclude_newer=None):
    """-> ({dist: version}, None) or (None, error text). Cached in resolve_cache.json."""
    global _cache
    cf = Path("resolve_cache.json")
    if not _cache and cf.exists():
        _cache = json.loads(cf.read_text())
    k = json.dumps([sorted(reqs), tag, exclude_newer])
    if k not in _cache:
        cmd = ["uv", "pip", "compile", "-", "--python", py(tag), "-q", "--no-header", "--no-annotate"]
        if exclude_newer:
            cmd += ["--exclude-newer", exclude_newer, "--exclude-newer-package", "setuptools=2020-01-01", "--exclude-newer-package", "wheel=2020-01-01"]   # sdist-only releases are built to read their metadata
        r = subprocess.run(cmd, input="\n".join(reqs) + "\n", capture_output=True, text=True)
        if r.returncode:
            _cache[k] = [None, " ".join(l for l in r.stderr.split("\n") if "UV_NATIVE_TLS" not in l).strip()[:600]]
        else:
            pins = dict(l.strip().split("==") for l in r.stdout.splitlines() if "==" in l and not l.startswith("#"))
            _cache[k] = [{norm(a): b.split(" ")[0] for a, b in pins.items()}, None]
        cf.write_text(json.dumps(_cache, indent=0))
    return tuple(_cache[k])


def ensure(dist, ver, tag):
    """Install dist==ver (no dependencies) into pk/<tag>/<dist>/<ver>; -> (path, None) or (None, error)."""
    d = Path("pk") / tag / dist / ver
    bad = d.with_suffix(d.suffix + ".failed")
    if d.exists():
        return str(d.resolve()), None
    if bad.exists():
        return None, bad.read_text()
    d.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["uv", "pip", "install", "-q", "--python", py(tag), "--no-deps", "--target", str(d), "%s==%s" % (dist, ver)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:   # an old sdist whose setup.py needs an old setuptools (MarkupSafe 0.23, 1.0): build with the tools of 2019
        subprocess.run(["rm", "-rf", str(d)])
        r = subprocess.run(cmd + ["--exclude-newer", "2020-01-01"], capture_output=True, text=True)
    if r.returncode:
        err = " ".join(l for l in r.stderr.split("\n") if "UV_NATIVE_TLS" not in l).strip()[:1500]
        subprocess.run(["rm", "-rf", str(d)])
        bad.write_text(err)
        return None, err
    return str(d.resolve()), None


def paths(pins, tag):
    out = []
    for dist, ver in sorted(pins.items()):
        p, err = ensure(dist, ver, tag)
        if err:
            return None, "install of %s==%s failed: %s" % (dist, ver, err)
        out.append(p)
    return out, None


def run(script, pins, tag, args=(), timeout=120):
    """Run `python -I script <paths joined by os.pathsep> args...`; -> (stdout, stderr, returncode)."""
    ps, err = paths(pins, tag)
    if err:
        return "", err, -1
    r = subprocess.run([py(tag), "-I", script, os.pathsep.join(ps)] + list(args), capture_output=True, text=True, timeout=timeout)
    return r.stdout, r.stderr, r.returncode
