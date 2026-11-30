"""Build a publish bundle and dry-run it against a checkout of the site.

usage:
  python3 -I pack.py --repo <site checkout> --out <dir> --kind new|update|probe --slug <slug> --lastmod YYYY-MM-DD
                     [--page-dir <dir whose contents become en/<slug>/>]
                     [--src-name <name> --src-dir <dir whose contents become .github/<name>/>]
                     [--card-title "..."] [--card-desc "..."]      (kind new; `code` in backticks)

Prints the bundle path and the line to pass to the Drive upload as a file reference.
The dry run applies the bundle to a copy of the checkout with the same code the site runs
(apply.py), so a bundle that passes here is accepted there unless the site changed in between.
"""
import argparse, hashlib, importlib.util, io, json, shutil, sys, tarfile, tempfile, time
from pathlib import Path

ap = argparse.ArgumentParser()
for a in ("repo", "out", "kind", "slug", "lastmod"):
    ap.add_argument("--" + a, required=True)
for a in ("page-dir", "src-name", "src-dir", "card-title", "card-desc"):
    ap.add_argument("--" + a)
A = ap.parse_args()
repo, out = Path(A.repo).resolve(), Path(A.out).resolve()
out.mkdir(parents=True, exist_ok=True)

manifest = {"kind": A.kind, "slug": A.slug, "lastmod": A.lastmod}
if A.kind == "new":
    manifest["card"] = {"title": A.card_title or "", "desc": A.card_desc or ""}
entries = [("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1).encode())]


def add_tree(src, prefix):
    src = Path(src)
    for p in sorted(src.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            entries.append(("files/%s/%s" % (prefix, p.relative_to(src).as_posix()), p.read_bytes()))


if A.page_dir:
    add_tree(A.page_dir, "en/" + A.slug)
if A.src_dir:
    if not A.src_name:
        sys.exit("--src-dir needs --src-name")
    add_tree(A.src_dir, ".github/" + A.src_name)

buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w:gz") as tf:
    for name, data in entries:
        ti = tarfile.TarInfo(name)
        ti.size, ti.mtime, ti.mode = len(data), 0, 0o644
        tf.addfile(ti, io.BytesIO(data))
blob = buf.getvalue()
sha = hashlib.sha256(blob).hexdigest()
name = "%s__%s__%s.tar.gz" % (time.strftime("%Y%m%d-%H%M", time.gmtime()), A.slug, sha[:16])
bundle = out / name
bundle.write_bytes(blob)

spec = importlib.util.spec_from_file_location("apply", repo / ".github" / "autopublish" / "apply.py")
apply = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apply)
with tempfile.TemporaryDirectory() as td:
    trial = Path(td) / "site"
    shutil.copytree(repo, trial, ignore=shutil.ignore_patterns(".git"))
    try:
        kind = apply.apply_one(bundle, trial)
    except apply.Reject as e:
        bundle.unlink()
        sys.exit("REJECTED (bundle deleted): %s" % e)
print("dry run ok: %s, %d files, %d bytes" % (kind, len(entries) - 1, len(blob)))
print("bundle: %s" % bundle)
print("file reference: sha256:%s:%s" % (sha, bundle))
