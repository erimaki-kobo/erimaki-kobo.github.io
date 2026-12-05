#!/usr/bin/env python3
"""Measure what llama-server does with each reasoning_effort value, per chat template.

For each template it starts llama-server on a tiny random-weight GGUF with
--chat-template-file <template>, then for each effort sends
  POST /apply-template          (same request parsing as /v1/chat/completions, returns the prompt)
  POST /v1/chat/completions     (max_tokens 1; only the HTTP status and error text are kept)
and compares the prompt with the prompt of a request without reasoning_effort.

usage: python3 -I server_matrix.py <llama-server binary> <toy.gguf> <templates dir> <out.jsonl> [template ...]
Already-measured templates in out.jsonl are skipped, so it can be resumed.
"""
import json, os, subprocess, sys, time, urllib.request, urllib.error

EFFORTS = ["none", "off", "minimal", "low", "medium", "high", "xhigh", "max", "bogus"]
PORT = 8097


def post(path, body, timeout=60):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (PORT, path), json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(txt)
        except ValueError:
            return e.code, {"raw": txt[:300]}


def err_text(j):
    if isinstance(j, dict) and isinstance(j.get("error"), dict):
        return j["error"].get("message", "")[:300]
    return json.dumps(j)[:300]


def measure(binary, model, tpath):
    log = open(tpath + ".server.log", "w")
    p = subprocess.Popen([binary, "-m", model, "--port", str(PORT), "-c", "1024", "-np", "1",
                          "--jinja", "--chat-template-file", tpath], stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(120):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/health" % PORT, timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            if p.poll() is not None:
                return {"server_failed": open(tpath + ".server.log").read()[-400:]}
            time.sleep(0.5)
        msgs = [{"role": "user", "content": "What is 2+2?"}]
        st, base = post("/apply-template", {"messages": msgs})
        out = {"base_status": st}
        base_prompt = base.get("prompt") if st == 200 else None
        if st != 200:
            out["base_error"] = err_text(base)
        res = {}
        for eff in EFFORTS:
            row = {}
            st, j = post("/apply-template", {"messages": msgs, "reasoning_effort": eff})
            row["apply_status"] = st
            if st == 200:
                prm = j.get("prompt")
                row["same_as_default"] = (prm == base_prompt)
                row["prompt_tail"] = prm[-160:]
                row["_prompt"] = prm
            else:
                row["apply_error"] = err_text(j)
            st, j = post("/v1/chat/completions", {"messages": msgs, "reasoning_effort": eff, "max_tokens": 1})
            row["chat_status"] = st
            if st != 200:
                row["chat_error"] = err_text(j)
            res[eff] = row
        for eff, row in res.items():
            if "_prompt" in row:
                row["same_as"] = [o for o, r2 in res.items() if o != eff and r2.get("_prompt") == row["_prompt"]]
        for row in res.values():
            row.pop("_prompt", None)
        out["results"] = res
        return out
    finally:
        p.terminate()
        p.wait(timeout=30)
        log.close()


def main():
    binary, model, tdir, outp = sys.argv[1:5]
    names = sys.argv[5:]
    done = set()
    if os.path.exists(outp):
        done = {json.loads(l)["template"] for l in open(outp)}
    for name in names:
        if name in done:
            continue
        t0 = time.time()
        r = measure(binary, model, os.path.join(tdir, name))
        r["template"] = name
        with open(outp, "a") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(name, "%.1fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
