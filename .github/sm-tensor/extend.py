#!/usr/bin/env python3
"""Extend hist.json (extract.py's output) to a newer tag, reading named files only.

usage: python3 extend.py <llama.cpp clone, blobless is enough> <hist.json in> <new tag> <hist.json out>

extract.py walks the whole history with `git log -S` and `git grep` over src/, common/ and ggml/src. This script
instead starts from a hist.json whose newest tag is older and reads only:
  * `git show refs/tags/bN:src/llama-arch.cpp` at every first-parent release tag after the old newest one
    (architectures and the deny list, parsed exactly as in extract.py), and
    `git log --first-parent -- src/llama-arch.cpp` between two tags for the commit of each change;
  * src/llama-model.cpp and src/llama.cpp at every new tag where one of them changed (the guard form);
  * for each tracked message, the files that held it (or last held it): at every new tag where one of those files
    changed, is the text still there. A message that moves to a file it was never in would be missed; the
    script stops if a message leaves every file it was known in, so that case is read by hand;
  * at the new tag: the facts extract.py asserts and docs/multi-gpu.md.
No git grep and no `git log -S`. Nothing is compiled or run.
"""
import json, re, subprocess, sys

REPO, H, NEW, OUT = sys.argv[1], json.load(open(sys.argv[2])), sys.argv[3], sys.argv[4]
OLD = H["newest_tag"]


def git(*a):
    return subprocess.run(["git", "-C", REPO] + list(a), check=True, capture_output=True, text=True, errors="replace").stdout


def show(tag, path):
    r = subprocess.run(["git", "-C", REPO, "show", "refs/tags/%s:%s" % (tag, path)], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else None


# ---- the new first-parent release tags ----
dates = {}
commits = git("rev-list", "--first-parent", "--reverse", "refs/tags/%s..refs/tags/%s" % (OLD, NEW)).split()
on_fp = {}
for line in git("for-each-ref", "--format=%(refname:short) %(objectname) %(*objectname)", "refs/tags").splitlines():
    p = line.split()
    if re.fullmatch(r"b\d+", p[0]):
        on_fp.setdefault(p[2] if len(p) == 3 else p[1], p[0])
new_tags = [on_fp[c] for c in commits if c in on_fp]
assert new_tags and new_tags[-1] == NEW, new_tags[-3:]
for t in new_tags:
    dates[t] = git("log", "-1", "--format=%cs", "refs/tags/" + t).strip()
alltags = [OLD] + new_tags
prev = {alltags[i + 1]: alltags[i] for i in range(len(new_tags))}


def changed(paths):
    """new tags at which one of the paths differs from the previous tag (first-parent commits in between touch it)"""
    out = []
    for t in new_tags:
        if git("log", "--first-parent", "--format=%H", "refs/tags/%s..refs/tags/%s" % (prev[t], t), "--", *paths).split():
            out.append(t)
    return out


# ---- architectures (parse_arch as in extract.py) ----
def parse_arch(src):
    m = re.search(r"LLM_ARCH_NAMES\s*=\s*\{(.*?)\n\};", src, re.S)
    names = dict(re.findall(r"\{\s*(LLM_ARCH_\w+)\s*,\s*\"([^\"]+)\"\s*\}", m.group(1)))
    assert len(names) > 100, len(names)
    f = re.search(r"bool llm_arch_supports_sm_tensor\(const llm_arch & arch\) \{\n    switch \(arch\) \{\n(.*?)\n    \}\n\}", src, re.S)
    body = re.sub(r"//[^\n]*", "", f.group(1))
    m2 = re.fullmatch(r"((?:\s*case LLM_ARCH_\w+:)+)\s*return false;\s*default:\s*return true;\s*", body)
    assert m2, body
    denied = re.findall(r"case (LLM_ARCH_\w+):", m2.group(1))
    notes = dict(re.findall(r"case (LLM_ARCH_\w+):\s*//\s*([^\n]+)", f.group(1)))
    for d in denied:
        assert d in names, d
    return names, set(denied), notes


archs = {a["name"]: a for a in H["archs"]}
state = {n: a["now"] for n, a in archs.items() if a["now"] != "gone"}
n_versions = 0
arch_tags = changed(["src/llama-arch.cpp"])
for t in arch_tags:
    names, denied, notes = parse_arch(show(t, "src/llama-arch.cpp"))
    n_versions += len(git("log", "--first-parent", "--format=%H", "refs/tags/%s..refs/tags/%s" % (prev[t], t), "--", "src/llama-arch.cpp").split())
    cur = {name: ("refused" if enum in denied else "accepted") for enum, name in names.items() if name != "(unknown)"}
    log = git("log", "--first-parent", "--format=%H%x09%s", "refs/tags/%s..refs/tags/%s" % (prev[t], t), "--", "src/llama-arch.cpp").splitlines()
    ev = []
    for name, st in cur.items():
        if name not in state:
            H["arch_first"][name] = t
            ev.append((name, st))
        elif state[name] != st:
            ev.append((name, st))
    for name in list(state):
        if name not in cur:
            ev.append((name, "gone"))
    for name, st in ev:
        # the commit: the one commit in the range if there is one; else the newest one whose version already shows the change
        commit, subject = log[0].split("\t", 1)
        if len(log) > 1:
            for line in log:            # newest first
                c, s = line.split("\t", 1)
                src_c = subprocess.run(["git", "-C", REPO, "show", c + ":src/llama-arch.cpp"], capture_output=True, text=True, errors="replace").stdout
                src_p = subprocess.run(["git", "-C", REPO, "show", c + "^:src/llama-arch.cpp"], capture_output=True, text=True, errors="replace").stdout
                n_c, d_c, _ = parse_arch(src_c)
                n_p, d_p, _ = parse_arch(src_p)
                st_c = {v: ("refused" if k in d_c else "accepted") for k, v in n_c.items()}.get(name, "gone")
                st_p = {v: ("refused" if k in d_p else "accepted") for k, v in n_p.items()}.get(name, "gone")
                if st_c == st and st_p != st:
                    commit, subject = c, s
                    break
        a = archs.setdefault(name, {"name": name, "hist": []})
        a["hist"].append({"build": t, "status": st, "commit": commit[:10], "subject": subject})
        a["now"] = st
    state = cur
    for name, a in archs.items():
        a["note"] = {names[e]: n.strip() for e, n in notes.items()}.get(name, "")

# ---- the guard (guard_form as in extract.py, on a tag instead of a commit) ----
def guard_form(t):
    model, llama = show(t, "src/llama-model.cpp"), show(t, "src/llama.cpp")
    k = model.index("LLAMA_SPLIT_MODE_TENSOR not implemented for architecture")
    cond = model[:k].splitlines()[-2].strip()
    if "params.split_mode == LLAMA_SPLIT_MODE_TENSOR" in cond:
        return "params"
    raise SystemExit("%s: the guard is no longer checked from the load parameters; read it with extract.py's guard_form" % t)


last = H["guard"][-1]["form"]
assert last == "params"
for t in changed(["src/llama-model.cpp", "src/llama.cpp"]):
    g = guard_form(t)
    assert g == last, (t, g)

# ---- messages: the files that held each one ----
for key, m in H["msgs"].items():
    files = sorted(set(m["now"]) | (set(m["spans"][-1]["files"]) if m["spans"] else set()))
    on = bool(m["now"])
    for t in changed(files):
        here = [f for f in files if (show(t, f) or "").find(m["text"]) >= 0]
        if bool(here) != on:
            raise SystemExit("%s: message %r %s at %s; read the history around it by hand" % (key, m["text"], "left every file it was in" if on else "is back", t))
        if on:
            m["spans"][-1]["files"] = here
    m["now"] = [f for f in files if (show(NEW, f) or "").find(m["text"]) >= 0]
    assert bool(m["now"]) == on, key

# ---- facts about the newest tag (as in extract.py) ----
src = lambda p: show(NEW, p)
fit_src, common_src = src("common/fit.cpp"), src("common/common.cpp")
assert 'LOG_WRN("%s: failed to fit params to free device memory: %s\\n"' in fit_src
assert "\n    common_fit_params(params.model.get_paths()" in common_src
before_ok = H["facts"]["before_first_values"]
facts = {
    "before_first_values": before_ok,
    "values_now": '{"-sm", "--split-mode"}, "{none,layer,row,tensor}"' in src("common/arg.cpp"),
    "moe_cache_flag": '{"--moe-cache-mib"}' in src("common/arg.cpp") and "(default: 0, disabled)" in src("common/arg.cpp"),
    "internal_two_only": "internal AllReduce only supports n_devices=2" in src("ggml/src/ggml-cuda/allreduce.cu"),
    "linux_default_nccl": "#if defined(__linux__)\n        ggml_backend_cuda_comm_init_nccl(ret);\n#else\n        ggml_backend_cuda_comm_init_internal(ret);" in src("ggml/src/ggml-cuda/ggml-cuda.cu"),
    "allreduce_values": all(('env_str == "%s"' % v) in src("ggml/src/ggml-cuda/ggml-cuda.cu") for v in ("nccl", "internal", "none")),
    "nccl_on_rccl_off": bool(re.search(r"option\(GGML_CUDA_NCCL\s+\"[^\"]*\"\s+ON\)", src("ggml/CMakeLists.txt"))) and bool(re.search(r"option\(GGML_HIP_RCCL\s+\"[^\"]*\"\s+OFF\)", src("ggml/CMakeLists.txt"))),
    "fa_auto_then_error": src("src/llama-context.cpp").index("enabling flash_attn since it is required for SPLIT_MODE_TENSOR") < src("src/llama-context.cpp").index("SPLIT_MODE_TENSOR requires flash_attn to be enabled"),
    "cpu_skipped": "skipping %s (%s) for tensor parallelism" in src("src/llama.cpp"),
    "moecache_throw": 'throw std::runtime_error("MoE cache does not support tensor parallelism")' in src("src/llama-moe-cache.cpp"),
    "hadamard_throw": "(prism.hadamard), use -sm layer" in src("src/llama-model.cpp"),
    "sampler_warn": 'LLAMA_LOG_WARN("%s: backend sampling not supported with SPLIT_MODE_TENSOR; using CPU' in src("src/llama-context.cpp"),
    "one_warn": 'LLAMA_LOG_WARN("%s: SPLIT_MODE_TENSOR being used for a single device is not recommended' in src("src/llama-context.cpp"),
}
assert all(facts.values()), facts

H.update({"newest_tag": NEW, "newest_commit": commits[-1][:10], "n_commits": H["n_commits"] + len(commits),
          "n_tags": H["n_tags"] + len(new_tags), "archs": sorted(archs.values(), key=lambda a: a["name"]),
          "doc_multi_gpu": src("docs/multi-gpu.md") or "", "n_arch_file_versions": H["n_arch_file_versions"] + n_versions, "facts": facts})
H["dates"].update(dates)
json.dump(H, open(OUT, "w"), indent=1)
print("new tags", len(new_tags), OLD, "->", NEW, "| arch.cpp changed at", len(arch_tags), "tags")
print("archs", len(archs), "refused now", sum(a["now"] == "refused" for a in archs.values()))
for a in archs.values():
    for h in a["hist"]:
        if h["build"] in dates:
            print("  ", a["name"], h["build"], h["status"], h["commit"], h["subject"])
