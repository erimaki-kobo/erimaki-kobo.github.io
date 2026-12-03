"""Build the evaluation and training text from CPython's standard library (a public code corpus).

usage: python prep_data.py <cpython checkout at v3.14.0> <out dir>
test.txt  = every 8th file of sorted(Lib/*.py), concatenated   (what every number on the page is measured on)
train.txt = the other files                                     (only used to train the toy models)
"""
import glob, hashlib, os, sys
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
files = sorted(glob.glob(os.path.join(src, "Lib", "*.py")))
assert len(files) == 153, len(files)
test = [f for i, f in enumerate(files) if i % 8 == 0]
train = [f for i, f in enumerate(files) if i % 8 != 0]
for name, fl in (("test", test), ("train", train)):
    data = b"".join(open(f, "rb").read() for f in fl)
    data.decode("utf-8")  # must be valid UTF-8
    open(os.path.join(out, name + ".txt"), "wb").write(data)
    print(name, len(fl), "files", len(data), "bytes", len(data.decode("utf-8")), "chars", "sha256", hashlib.sha256(data).hexdigest())
print("test files:", " ".join(os.path.basename(f) for f in test))
