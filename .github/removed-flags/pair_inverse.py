"""Add the --enable-X / --disable-X names that vLLM v0.33.0 and later generate (EnableDisableAction) to out/data.json.
Run after build_data.py and before build_page.py:  python3 pair_inverse.py out/data.json vllm_cli_paired.json
vllm_cli_paired.json lists, per release, the generated names; vllm_serve_opts.py regenerates the list for an installed vLLM.
--disable-log-requests is the case that matters: removed after v0.16.0, accepted again from v0.33.0 as the
off switch of --enable-log-requests."""
import json, sys
data_p, pair_p = sys.argv[1], sys.argv[2]
D, P = json.load(open(data_p)), json.load(open(pair_p))
L = D["libs"]["vllm_cli"]
T = L["tags"]
added = 0
for tag, names in P.items():
    if not tag.startswith("v") or tag not in T:
        continue
    i = T.index(tag)
    for n in names:
        r = L["names"].setdefault(n, [])
        if any(a <= i <= b for a, b in r):
            continue
        r.append([i, i])
        r.sort()
        merged = []
        for a, b in r:
            if merged and a <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        L["names"][n] = merged
        added += 1
json.dump(D, open(data_p, "w"), separators=(",", ":"))
print("added", added, "release-name pairs; --disable-log-requests:", [(T[a], T[b]) for a, b in L["names"]["--disable-log-requests"]])
