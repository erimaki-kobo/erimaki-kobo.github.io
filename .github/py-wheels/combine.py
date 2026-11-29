"""Combine the measured pip runs into measured.json for the page.

  real/<pkg>@<py>@<free|pin>@<glibc>.json  wheels-only runs (pip --only-binary=:all: --platform ..., and uv)
  deflt/<pkg>@<py>.json + .log             plain `pip install --dry-run <pkg>` on this machine (glibc 2.39)
usage: python3 -I combine.py targets.txt measured.json
"""
import json, re, sys
from pathlib import Path

PYS = ["3.10", "3.11", "3.12", "3.13", "3.14", "3.14t", "3.15", "3.15t"]
# what each source build needs, from the sdist contents (build backend, Cargo.toml, C/C++ sources)
SDIST_KIND = {
    "rouge-score": "pure", "sqlitedict": "pure", "word2number": "pure",
    "tokenizers": "rust", "safetensors": "rust", "hf-xet": "rust", "orjson": "rust", "outlines-core": "rust", "llguidance": "rust",
    "psutil": "c", "brotli": "c", "audioop-lts": "c", "numba": "c", "xgrammar": "c++", "lxml": "c", "av": "c",
    "vllm": "cuda", "flashinfer-python": "cuda",
}


def norm(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def default_failure(log):
    m = re.findall(r"Failed to build '([^']+)'", log)
    if m:
        pkg = norm(m[-1])
        if "only versions >=" in log and "Cannot install on Python version" in log:
            g = re.search(r"Cannot install on Python version ([\d.]+); only versions ([^ ]+) are supported", log)
            return {"kind": "build", "pkg": pkg, "msg": g.group(0) if g else ""}
        return {"kind": "build", "pkg": pkg}
    m = re.findall(r"No matching distribution found for (\S+)", log)
    if m:
        return {"kind": "nodist", "pkg": norm(re.split(r"[<>=!~;\[ ]", m[-1])[0])}
    if "wheel_stub" in log:
        return {"kind": "stub"}
    m = re.search(r"Cargo, the Rust package manager, is not installed", log)
    if m or "metadata-generation-failed" in log:
        return {"kind": "meta"}
    return {"kind": "other"}


targets = [l.strip() for l in open(sys.argv[1]) if l.strip()]
out = {"pys": PYS, "sdist_kind": SDIST_KIND, "t": {}}
for t in targets:
    row = {}
    latest = None
    for py in PYS:
        c = {}
        d = json.load(open("deflt/%s@%s.json" % (t, py)))
        if d["rc"] == 0:
            c["def"] = {"v": d["pins"].get(norm(t)), "src": sorted(d["sdists"])}
        elif d["rc"] == 124:
            c["def"] = {"fail": {"kind": "timeout", "pkg": norm(t)}}
        else:
            c["def"] = {"fail": default_failure(Path("deflt/%s@%s.log" % (t, py)).read_text())}
        for g in ("28", "35"):
            f = json.load(open("real/%s@%s@free@%s.json" % (t, py, g)))
            p = json.load(open("real/%s@%s@pin@%s.json" % (t, py, g)))
            latest = p["req"].split("==")[1]
            got = f["pip"].get(norm(t)) if f["pip_rc"] == 0 else None
            ugot = f["uv"].get(norm(t)) if f["uv_rc"] == 0 else None
            blk = None
            if p["pip_rc"] != 0:
                log = Path("real/%s@%s@pin@%s.pip.log" % (t, py, g)).read_text()
                m = re.findall(r"No matching distribution found for (.+)", log)
                blk = m[-1].strip() if m else "conflict"
                if blk.startswith(t + "=="):
                    blk = "self"
            c["wo" + g] = {"v": got, "uv": ugot, "latest_ok": p["pip_rc"] == 0, "blk": blk}
        row[py] = c
    out["t"][t] = {"latest": latest, "py": row}
Path(sys.argv[2]).write_text(json.dumps(out, indent=0))
print("targets", len(out["t"]))
