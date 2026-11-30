#!/usr/bin/env python3
"""Check data.json against the source of sampled release tags, with a reader that shares no code with extract.py.

usage: python3 validate.py <llama.cpp checkout> <data.json> <expected.json>

For every sampled tag and every architecture in data.json: is the architecture's enum listed between the
opening of llm_arch_supports_sm_tensor() and its `default:`? Also greps each message at the tags around its
range. Writes the (tag, architecture, status) triples for test_page.js. Must print `mismatches: 0`.
"""
import json, re, subprocess, sys

REPO, D = sys.argv[1], json.load(open(sys.argv[2]))


def show(tag, path):
    return subprocess.run(["git", "-C", REPO, "show", tag + ":" + path], check=True, capture_output=True, text=True, errors="replace").stdout


def num(b):
    return int(b[1:])


tags = sorted({l.strip() for l in subprocess.run(["git", "-C", REPO, "tag", "--contains", "d6f3030047"], check=True, capture_output=True, text=True).stdout.split() if re.fullmatch(r"b\d+", l)}, key=num)
tags = [t for t in tags if num(t) <= num(D["newest"])]
pos = {t: i for i, t in enumerate(tags)}
sample = {tags[0], tags[-1]} | set(tags[::60])
for a in D["archs"]:
    for b, _, _ in a["hist"]:
        sample.add(b)
        if pos[b] > 0:
            sample.add(tags[pos[b] - 1])   # the tag just before every change
sample = sorted(sample, key=num)

bad, triples = 0, []
for t in sample:
    src = show(t, "src/llama-arch.cpp")
    i = src.index("bool llm_arch_supports_sm_tensor(")
    deny = src[i:src.index("default:", i)]
    for a in D["archs"]:
        k = src.find('"%s"' % a["name"], 0, src.index("LLM_KV_NAMES"))
        if k < 0:
            got = "unknown"
        else:
            enum = src[:k].rsplit("{", 1)[1].split(",")[0].strip()
            got = "refused" if ("case %s:" % enum) in deny else "accepted"
        want = "unknown"
        for b, s, _ in a["hist"]:
            if num(b) <= num(t):
                want = s
        triples.append([t, a["name"], got])
        if got != want:
            bad += 1
            print("MISMATCH", t, a["name"], "source:", got, "data:", want)

FILES = ["src", "common", "ggml/src"]
NEEDLE = {"arch": "LLAMA_SPLIT_MODE_TENSOR not implemented for architecture", "op": "ggml op not implemented: %s",
          "mulmat": "unsupported mul_mat split states", "assert_ne": "GGML_ASSERT(split_state.ne[j] * tensor->src[i]->ne[src_ss[i].axis]",
          "assert_axis0": "GGML_ASSERT(tensor_axis_0 != nullptr)", "nccl_new": "NCCL not compiled in; falling back to internal AllReduce",
          "nccl_virtual": "NCCL disabled: virtual devices in use"}
checked = 0
for m in D["msgs"]:
    needle = NEEDLE.get(m["id"], m["text"])
    for edge, inside in ((m["first"], True), (m["gone"], False)):
        if edge is None:
            continue
        for t, exp in ((edge, inside), (tags[pos[edge] - 1] if pos[edge] > 0 else None, not inside)):
            if t is None:
                continue
            r = subprocess.run(["git", "-C", REPO, "grep", "-q", "-F", "-e", needle, t, "--"] + FILES)
            checked += 1
            if (r.returncode == 0) != exp:
                bad += 1
                print("MISMATCH message", m["id"], t, "present:", r.returncode == 0, "expected:", exp)
    r = subprocess.run(["git", "-C", REPO, "grep", "-q", "-F", "-e", needle, D["newest"], "--"] + FILES)
    checked += 1
    if (r.returncode == 0) != (m["gone"] is None):
        bad += 1
        print("MISMATCH message at newest", m["id"])
json.dump(triples, open(sys.argv[3], "w"))
print("tags sampled:", len(sample), "architecture checks:", len(triples), "message checks:", checked)
print("mismatches:", bad)
sys.exit(1 if bad else 0)
