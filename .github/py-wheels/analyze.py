"""Read PyPI JSON for each package and record, per release and per Python version, whether
pip can install a wheel on Linux x86_64 (glibc) and the lowest glibc that wheel needs.

usage: python3 -I analyze.py json/ pkgs.txt data.json

Per release and Python the code is:
  a number N  -> a wheel installs on glibc >= 2.N (0 = pure-Python wheel, any platform)
  "a" + N     -> same, but the wheel is an abi3 / abi3t wheel built for an older Python
  "p"         -> requires_python excludes this Python (pip skips the release)
  "s"         -> no wheel for this Python; pip would build the sdist
  "x"         -> no wheel and no sdist
"""
import json, sys, re
from pathlib import Path
from packaging.utils import parse_wheel_filename, InvalidWheelFilename
from packaging.version import Version, InvalidVersion
from packaging.specifiers import SpecifierSet, InvalidSpecifier

PYS = ["3.10", "3.11", "3.12", "3.13", "3.14", "3.14t", "3.15", "3.15t"]
SINCE = "2021-10-01"  # Python 3.10.0 came out on 2021-10-04
_LEGACY = {"manylinux1": 5, "manylinux2010": 12, "manylinux2014": 17}


def py_parts(p):
    ft = p.endswith("t")
    mj, mn = p.rstrip("t").split(".")
    return int(mj), int(mn), ft


def glibc_minor(plat):
    """glibc minor a linux x86_64 platform tag needs; 0 for 'any'; None if not glibc x86_64."""
    if plat == "any":
        return 0
    m = re.fullmatch(r"manylinux_2_(\d+)_x86_64", plat)
    if m:
        return int(m.group(1))
    for k, v in _LEGACY.items():
        if plat == k + "_x86_64":
            return v
    return None  # musllinux, plain linux_x86_64 (pip refuses it from an index), other arch


def interp_ok(tag, p):
    """(ok, is_abi3) for the interpreter/abi part of a tag on CPython p."""
    mj, mn, ft = py_parts(p)
    interp, abi = tag.interpreter, tag.abi
    if abi == "none":
        if interp in ("py3", "py2.py3"):
            return True, False
        m = re.fullmatch(r"py3(\d+)", interp)
        if m:
            return int(m.group(1)) <= mn, False
        m = re.fullmatch(r"cp3(\d+)", interp)
        if m:
            return int(m.group(1)) == mn, False
        return False, False
    m = re.fullmatch(r"cp3(\d+)", interp)
    if not m:
        return False, False
    n = int(m.group(1))
    if abi == "abi3":
        return (not ft) and n <= mn, n < mn
    if abi == "abi3t":
        return ft and n <= mn, n < mn
    if abi == "cp3%d" % n:
        return (not ft) and n == mn, False
    if abi == "cp3%dt" % n:
        return ft and n == mn, False
    return False, False


def rp_ok(rp, p):
    if not rp:
        return True
    mj, mn, ft = py_parts(p)
    try:
        return SpecifierSet(rp).contains("%d.%d.0" % (mj, mn), prereleases=True)
    except InvalidSpecifier:
        return True


def wheel_code(wheels, rp, has_sdist, p):
    best = None  # (glibc, abi3)
    for fn, frp, tags in wheels:
        if not rp_ok(frp, p):
            continue
        for t in tags:
            g = glibc_minor(t.platform)
            if g is None:
                continue
            ok, a3 = interp_ok(t, p)
            if ok and (best is None or g < best[0] or (g == best[0] and not a3 and best[1])):
                best = (g, a3)
    if best is not None:
        return ("a%d" % best[0]) if best[1] else best[0]
    if not rp_ok(rp, p):
        return "p"
    return "s" if has_sdist else "x"


def analyse(j):
    rels = []
    for v, files in j["releases"].items():
        try:
            V = Version(v)
        except InvalidVersion:
            continue
        if V.is_prerelease or V.is_devrelease:
            continue
        files = [f for f in files if not f.get("yanked")]
        if not files:
            continue
        up = min(f["upload_time_iso_8601"] for f in files)[:10]
        if up < SINCE:
            continue
        rp = next((f.get("requires_python") for f in files if f.get("requires_python")), None)
        has_sdist = any(f["packagetype"] == "sdist" for f in files)
        wheels = []
        for f in files:
            if f["packagetype"] != "bdist_wheel":
                continue
            try:
                tags = parse_wheel_filename(f["filename"])[3]
            except InvalidWheelFilename:
                continue
            wheels.append((f["filename"], f.get("requires_python") or rp, tags))
        rels.append((V, [v, up, rp or "", [wheel_code(wheels, rp, has_sdist, p) for p in PYS]]))
    rels.sort(key=lambda x: x[0])
    return [r for _, r in rels]


if __name__ == "__main__":
    jd, pk, outp = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    pk_list = [l.split("#")[0].strip() for l in open(pk)]
    data = {"pys": PYS, "since": SINCE, "pkgs": {}}
    for name in [x for x in pk_list if x]:
        j = json.load(open(jd / (name + ".json")))
        data["pkgs"][name] = analyse(j)
    Path(outp).write_text(json.dumps(data, separators=(",", ":")))
    for name, rels in data["pkgs"].items():
        v, d, rp, codes = rels[-1]
        print("%-24s %-12s %-10s %-22s %s" % (name, v, d, rp, " ".join("%s:%s" % (p, c) for p, c in zip(PYS, codes))))
