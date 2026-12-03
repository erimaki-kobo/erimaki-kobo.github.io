"""Collect the run_matrix.sh outputs, the baselines and the versions into one results.json.
usage: python collect.py <out dir> <llama.cpp dir> <toys dir> > results.json
"""
import json, os, re, subprocess, sys
out, lcpp, toys = sys.argv[1], sys.argv[2], sys.argv[3]
res = {"llama_cpp_tag": subprocess.run(["git", "-C", lcpp, "describe", "--tags"], capture_output=True, text=True).stdout.strip(),
       "llama_cpp_commit": subprocess.run(["git", "-C", lcpp, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
       "baselines": json.load(open(os.path.join(out, "baselines.json"))), "runs": []}
for k in ("gpt-2", "llama-spm", "llama-bpe"):
    for c in (128, 512, 1024):
        n = f"{k}.c{c}"
        log = open(os.path.join(out, n + ".ppl.log"), errors="replace").read()
        m = re.search(r"Final estimate: PPL = ([0-9.]+) \+/- ([0-9.]+)", log)
        ch = re.search(r"calculating perplexity over (\d+) chunks, n_ctx=(\d+)", log)
        ref = json.load(open(os.path.join(out, n + ".ref.json")))
        bpb = json.load(open(os.path.join(out, n + ".bpb.json")))
        assert int(ch.group(1)) == ref["n_chunk"] == bpb["n_chunk"] and int(ch.group(2)) == c
        assert ref["count"] == bpb["tokens_scored"] and ref["n_tokens"] == bpb["tokens_in_text"]
        res["runs"].append({"model": k, "n_ctx": c, "ppl_llama": float(m.group(1)), "ppl_err": float(m.group(2)),
                            "ppl_torch": ref["ppl"], "nll_torch": ref["nll_nats"], **{x: bpb[x] for x in (
                                "n_chunk", "tokens_in_text", "tokens_scored", "bytes_covered", "bytes_per_token", "nats_per_token",
                                "bits_per_token", "bits_per_byte", "bits_per_char", "share_of_text_scored",
                                "bits_per_byte_whole_file_shortcut", "file_bytes", "piece_bytes", "bos_added")}})
n = "llama-spm.c256.chunks40"
log = open(os.path.join(out, n + ".ppl.log"), errors="replace").read()
ref = json.load(open(os.path.join(out, n + ".ref.json")))
bpb = json.load(open(os.path.join(out, n + ".bpb.json")))
assert ref["count"] == bpb["tokens_scored"]
res["partial_run"] = {"model": "llama-spm", "n_ctx": 256, "chunks": 40, "ppl_llama": float(re.search(r"Final estimate: PPL = ([0-9.]+)", log).group(1)),
                      "ppl_torch": ref["ppl"], **{x: bpb[x] for x in ("tokens_scored", "bytes_covered", "bits_per_byte", "bits_per_byte_whole_file_shortcut", "share_of_text_scored")}}
rows = [l.split() for l in open(os.path.join(out, "type1.log"), errors="replace").read().splitlines() if re.fullmatch(r"\s*\d+\s+[0-9.]+\s+[0-9.]+\s+[0-9.]+\s*", l)]
res["output_type_1_rows"] = [[float(x) for x in r] for r in rows]
for k in ("gpt-2", "llama-spm", "llama-bpe"):
    cfg = json.load(open(os.path.join(toys, k, "config.json")))
    res.setdefault("toys", {})[k] = {"arch": cfg["model_type"], "layers": cfg.get("n_layer", cfg.get("num_hidden_layers")),
                                    "width": cfg.get("n_embd", cfg.get("hidden_size")), "vocab": cfg["vocab_size"]}
print(json.dumps(res, indent=1))
