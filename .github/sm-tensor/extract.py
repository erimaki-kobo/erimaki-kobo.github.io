#!/usr/bin/env python3
"""Read the history of llama.cpp's --split-mode tensor checks from a git checkout.

usage: python3 extract.py <llama.cpp checkout> <out.json>

Walks the first-parent history from the commit that added LLAMA_SPLIT_MODE_TENSOR (d6f3030047, PR #19378)
to the newest b#### tag and records, per release tag:
  * which architectures llm_arch_supports_sm_tensor() refuses (src/llama-arch.cpp)
  * when each architecture name entered LLM_ARCH_NAMES
  * the first and last tag whose source contains each tracked message / identifier
  * how the "not implemented for architecture" guard is written (three forms, one of them unreachable)
Nothing is compiled or run.
"""
import json, re, subprocess, sys

REPO, OUT = sys.argv[1], sys.argv[2]
FIRST = "d6f3030047f85a98b009189e76f441fe818ea44d"


def git(*a):
    return subprocess.run(["git", "-C", REPO] + list(a), check=True, capture_output=True, text=True, errors="replace").stdout


# ---- commits and tags -------------------------------------------------------------------------
tagmap = {}
for line in git("for-each-ref", "--format=%(objectname) %(refname:short)", "refs/tags").splitlines():
    sha, name = line.split()
    if re.fullmatch(r"b\d+", name):
        tagmap[sha] = name
newest = max(tagmap.values(), key=lambda t: int(t[1:]))
commits = git("rev-list", "--first-parent", "--reverse", FIRST + "^.." + newest).split()
assert commits[0] == FIRST, commits[0]
idx = {c: i for i, c in enumerate(commits)}
tag_at = [tagmap.get(c) for c in commits]
assert tag_at[0] == "b8738" and tag_at[-1] == newest, (tag_at[0], tag_at[-1])
# build_of[i] = first release tag that contains commit i
build_of, nxt = [None] * len(commits), None
for i in range(len(commits) - 1, -1, -1):
    if tag_at[i]:
        nxt = tag_at[i]
    build_of[i] = nxt
tags = [t for t in tag_at if t]
tag_date, tagset = {}, set(tags)
for line in git("for-each-ref", "--format=%(refname:short) %(committerdate:short)", "refs/tags").splitlines():
    p = line.split()
    if len(p) == 2 and p[0] in tagset:   # tags outside the walked range may have no date in a shallow clone
        tag_date[p[0]] = p[1]
assert len(tag_date) == len(tags)


def prev_tag(t):
    return tags[tags.index(t) - 1]


def touching(*paths):
    """indices of first-parent commits in range that change any of the paths (plus index 0)"""
    out = git("log", "--first-parent", "--format=%H", FIRST + "^.." + newest, "--", *paths).split()
    return sorted({0} | {idx[c] for c in out})


def show(i, path):
    r = subprocess.run(["git", "-C", REPO, "show", commits[i] + ":" + path], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else None


# ---- architectures ----------------------------------------------------------------------------
def parse_arch(src):
    m = re.search(r"LLM_ARCH_NAMES\s*=\s*\{(.*?)\n\};", src, re.S)
    names = dict(re.findall(r"\{\s*(LLM_ARCH_\w+)\s*,\s*\"([^\"]+)\"\s*\}", m.group(1)))
    assert len(names) > 100, len(names)
    f = re.search(r"bool llm_arch_supports_sm_tensor\(const llm_arch & arch\) \{\n    switch \(arch\) \{\n(.*?)\n    \}\n\}", src, re.S)
    body = re.sub(r"//[^\n]*", "", f.group(1))
    # the function must be exactly: a run of cases, return false, default, return true
    m2 = re.fullmatch(r"((?:\s*case LLM_ARCH_\w+:)+)\s*return false;\s*default:\s*return true;\s*", body)
    assert m2, body
    denied = re.findall(r"case (LLM_ARCH_\w+):", m2.group(1))
    notes = dict(re.findall(r"case (LLM_ARCH_\w+):\s*//\s*([^\n]+)", f.group(1)))
    for d in denied:
        assert d in names, d
    return names, set(denied), notes


arch_first, state, events, notes_now = {}, {}, [], {}
per_change = []
for i in touching("src/llama-arch.cpp"):
    names, denied, notes = parse_arch(show(i, "src/llama-arch.cpp"))
    b = build_of[i]
    cur = {}
    for enum, name in names.items():
        if name == "(unknown)":
            continue
        cur[name] = "refused" if enum in denied else "accepted"
    for name, st in cur.items():
        if name not in state:
            arch_first[name] = b
            events.append({"build": b, "commit": commits[i][:10], "arch": name, "to": st, "from": None})
        elif state[name] != st:
            events.append({"build": b, "commit": commits[i][:10], "arch": name, "to": st, "from": state[name]})
    for name in list(state):
        if name not in cur:
            events.append({"build": b, "commit": commits[i][:10], "arch": name, "to": "gone", "from": state[name]})
    state = cur
    notes_now = {names[e]: n.strip() for e, n in notes.items()}
    per_change.append((i, dict(cur)))

subj = {}
for e in events:
    if e["commit"] not in subj:
        subj[e["commit"]] = git("log", "-1", "--format=%s", e["commit"]).strip()
    e["subject"] = subj[e["commit"]]

archs = {}
for e in events:
    a = archs.setdefault(e["arch"], {"name": e["arch"], "hist": []})
    a["hist"].append({"build": e["build"], "status": e["to"], "commit": e["commit"], "subject": e["subject"]})
for name, a in archs.items():
    a["now"] = a["hist"][-1]["status"]
    a["note"] = notes_now.get(name, "")

# ---- the guard --------------------------------------------------------------------------------
def guard_form(i):
    model, llama = show(i, "src/llama-model.cpp"), show(i, "src/llama.cpp")
    k = model.index("LLAMA_SPLIT_MODE_TENSOR not implemented for architecture")
    cond = model[:k].splitlines()[-2].strip()
    if "params.split_mode == LLAMA_SPLIT_MODE_TENSOR" in cond:
        return "params"           # checked from the load parameters: always reachable
    assert "devices[0].is_meta" in cond, cond
    fn = re.findall(r"\n(\w[^\n(]*?)\b(\w+(?:::\w+)?)\([^\n]*\) \{\n", model[:k])[-1][1]
    if fn == "llama_model::load_arch":
        # devices are filled in llama_model_load_from_file_impl before llama_model_load() calls load_arch()
        a, b_, c = llama.index("ggml_backend_meta_device("), llama.index("= llama_model_load(metadata"), llama.index("model.load_arch(ml)")
        assert a < b_ and c < a, (a, b_, c)   # load_arch sits in llama_model_load (defined above), called after the devices exist
        return "devices-ok"
    assert fn == "llama_model_create", fn
    body = llama[llama.index("static std::pair<int, llama_model *> llama_model_load("):]
    a, b_ = body.index("llama_model_create(ml, params)"), body.index("llama_prepare_model_devices(params")
    assert a < b_, (a, b_)        # model created (and checked) before its device list is filled: the list is empty
    assert "devices.push_back" not in model[k - 3000:k] and "devices.emplace_back" not in model[k - 3000:k]
    return "devices-empty"


guard, last = [], None
for i in touching("src/llama-model.cpp", "src/llama.cpp"):
    g = guard_form(i)
    if g != last:
        guard.append({"build": build_of[i], "commit": commits[i][:10], "form": g, "subject": git("log", "-1", "--format=%s", commits[i]).strip()})
        last = g

# ---- messages and identifiers -----------------------------------------------------------------
TRACK = {
    "arch": "LLAMA_SPLIT_MODE_TENSOR not implemented for architecture",
    "fit": "llama_params_fit is not implemented for SPLIT_MODE_TENSOR, abort",
    "fa": "SPLIT_MODE_TENSOR requires flash_attn to be enabled",
    "fa_auto": "enabling flash_attn since it is required for SPLIT_MODE_TENSOR",
    "kvq": "simultaneous use of SPLIT_MODE_TENSOR and KV cache quantization not implemented",
    "ndev": "LLAMA_SPLIT_MODE_TENSOR needs >= 1 devices",
    "one": "SPLIT_MODE_TENSOR being used for a single device is not recommended",
    "sampler": "backend sampling not supported with SPLIT_MODE_TENSOR; using CPU",
    "hadamard": "LLAMA_SPLIT_MODE_TENSOR is not supported for models with Hadamard-folded weights",
    "moecache": "MoE cache does not support tensor parallelism",
    "multibuf": "multi buffers are not supported by the meta backend",
    "mulmat": "unsupported mul_mat split states",
    "op": "ggml op not implemented: %s",
    "permview": "view of permuted tensor not implemented",
    # the assert spans two source lines; its first line is the needle
    "assert_ne": "GGML_ASSERT(split_state.ne[j] * tensor->src[i]->ne[src_ss[i].axis]",
    "assert_axis0": "GGML_ASSERT(tensor_axis_0 != nullptr)",
    "assert_size": "GGML_ASSERT(size == ggml_nbytes(tensor))",
    "nccl_old": "NVIDIA Collective Communications Library (NCCL) is unavailable, multi GPU performance will be suboptimal",
    "nccl_new": "NCCL not compiled in; falling back to internal AllReduce",
    "nccl_virtual": "NCCL disabled: virtual devices in use",
    "env_allreduce": "GGML_CUDA_ALLREDUCE",
    "env_p2p": "GGML_CUDA_P2P",
    "env_meta_debug": "GGML_META_DEBUG",
    "sycl_comm": "ggml_backend_sycl_comm_allreduce_tensor",
    "vk_comm": "ggml_backend_vk_comm_allreduce_tensor",
    "rccl": "GGML_HIP_RCCL",
}
PATHS = ["src", "common", "ggml/src", "ggml/CMakeLists.txt"]
ONLY = {"assert_size": ["ggml/src/ggml-backend-meta.cpp"], "assert_axis0": ["src/llama-model.cpp"], "op": ["ggml/src/ggml-backend-meta.cpp"]}


def present(i, s, paths):
    r = subprocess.run(["git", "-C", REPO, "grep", "-l", "-F", "-e", s, commits[i], "--"] + paths, capture_output=True, text=True)
    return sorted(x.split(":", 1)[1] for x in r.stdout.split())


msgs = {}
for key, s in TRACK.items():
    paths = ONLY.get(key, PATHS)
    cand = git("log", "--first-parent", "--format=%H", "-S" + s, FIRST + "^.." + newest, "--", *paths).split()
    cand = sorted({0} | {idx[c] for c in cand})
    spans, on = [], False
    for i in cand:
        files = present(i, s, paths)
        if bool(files) != on:
            on = bool(files)
            if on:
                spans.append({"first": build_of[i], "first_commit": commits[i][:10], "files": files})
            else:
                spans[-1]["gone"] = build_of[i]
                spans[-1]["last"] = prev_tag(build_of[i])
                spans[-1]["gone_commit"] = commits[i][:10]
                spans[-1]["gone_subject"] = git("log", "-1", "--format=%s", commits[i]).strip()
        elif on:
            spans[-1]["files"] = files
    for sp in spans:
        sp["first_subject"] = git("log", "-1", "--format=%s", sp["first_commit"]).strip()
    msgs[key] = {"text": s, "spans": spans, "now": present(len(commits) - 1, s, paths)}
    assert bool(msgs[key]["now"]) == (bool(spans) and "gone" not in spans[-1]), key

# --fit: the message is a warning and the caller does not look at the result (newest tag)
fit_src, common_src = show(len(commits) - 1, "common/fit.cpp"), show(len(commits) - 1, "common/common.cpp")
assert 'LOG_WRN("%s: failed to fit params to free device memory: %s\\n"' in fit_src
assert "\n    common_fit_params(params.model.get_paths()" in common_src   # a bare statement: status unused
fit_is_warning = True

# facts the page states about the newest tag and about the build before the first one
def src_newest(path):
    return show(len(commits) - 1, path)


before = git("show", FIRST + "^:common/arg.cpp")
facts = {
    "before_first_values": '"{none,layer,row}"' in before and '"tensor"' not in before[before.index('"--split-mode"'):][:1500],
    "values_now": '{"-sm", "--split-mode"}, "{none,layer,row,tensor}"' in src_newest("common/arg.cpp"),
    "moe_cache_flag": '{"--moe-cache-mib"}' in src_newest("common/arg.cpp") and "(default: 0, disabled)" in src_newest("common/arg.cpp"),
    "internal_two_only": "internal AllReduce only supports n_devices=2" in src_newest("ggml/src/ggml-cuda/allreduce.cu"),
    "linux_default_nccl": "#if defined(__linux__)\n        ggml_backend_cuda_comm_init_nccl(ret);\n#else\n        ggml_backend_cuda_comm_init_internal(ret);" in src_newest("ggml/src/ggml-cuda/ggml-cuda.cu"),
    "allreduce_values": all(('env_str == "%s"' % v) in src_newest("ggml/src/ggml-cuda/ggml-cuda.cu") for v in ("nccl", "internal", "none")),
    "nccl_on_rccl_off": bool(re.search(r"option\(GGML_CUDA_NCCL\s+\"[^\"]*\"\s+ON\)", src_newest("ggml/CMakeLists.txt"))) and bool(re.search(r"option\(GGML_HIP_RCCL\s+\"[^\"]*\"\s+OFF\)", src_newest("ggml/CMakeLists.txt"))),
    "fa_auto_then_error": src_newest("src/llama-context.cpp").index("enabling flash_attn since it is required for SPLIT_MODE_TENSOR") < src_newest("src/llama-context.cpp").index("SPLIT_MODE_TENSOR requires flash_attn to be enabled"),
    "cpu_skipped": "skipping %s (%s) for tensor parallelism" in src_newest("src/llama.cpp"),
    "moecache_throw": 'throw std::runtime_error("MoE cache does not support tensor parallelism")' in src_newest("src/llama-moe-cache.cpp"),
    "hadamard_throw": "(prism.hadamard), use -sm layer" in src_newest("src/llama-model.cpp"),
    "sampler_warn": 'LLAMA_LOG_WARN("%s: backend sampling not supported with SPLIT_MODE_TENSOR; using CPU' in src_newest("src/llama-context.cpp"),
    "one_warn": 'LLAMA_LOG_WARN("%s: SPLIT_MODE_TENSOR being used for a single device is not recommended' in src_newest("src/llama-context.cpp"),
}
assert all(facts.values()), facts

# docs/multi-gpu.md at the newest tag: which refused architectures does it name, which messages does it still list
doc = show(len(commits) - 1, "docs/multi-gpu.md") or ""
json.dump({
    "first_tag": tags[0], "newest_tag": newest, "dates": tag_date, "n_commits": len(commits), "n_tags": len(tags),
    "newest_commit": commits[-1][:10], "archs": sorted(archs.values(), key=lambda a: a["name"]),
    "arch_first": arch_first, "guard": guard, "msgs": msgs, "doc_multi_gpu": doc,
    "n_arch_file_versions": len(per_change), "fit_is_warning": fit_is_warning, "facts": facts,
}, open(OUT, "w"), indent=1)
print("commits", len(commits), "tags", len(tags), tags[0], "->", newest)
print("archs", len(archs), "refused now", sum(a["now"] == "refused" for a in archs.values()))
print("guard", [(g["build"], g["form"]) for g in guard])
for k, m in msgs.items():
    print(k, [(s["first"], s.get("gone")) for s in m["spans"]])
