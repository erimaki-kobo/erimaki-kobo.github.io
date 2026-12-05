#!/usr/bin/env python3
"""Render every chat template in llama.cpp's models/templates with each reasoning_effort
value, the way Hugging Face transformers' apply_chat_template does (jinja2 immutable
sandbox, trim_blocks, lstrip_blocks, loopcontrols, tojson, raise_exception, strftime_now).
vLLM and SGLang render templates through transformers, so this is what they render.

For each template and effort it records, under three enable_thinking settings
(unset / true / false) plus "as vLLM sends it" (enable_thinking = effort != "none"):
  error    the template raised (message kept)
  default  the prompt is byte-identical to the prompt without reasoning_effort
  level    a distinct prompt; 'same_as' lists other efforts with the identical prompt;
           'verbatim' is true when the value is printed into the prompt but the template
           source never names it (an untrained value the model will see as text)

usage: python3 -I render_templates.py <llama.cpp checkout> <out.jsonl>
"""
import json, os, re, sys
from datetime import datetime
import jinja2
import jinja2.ext
import jinja2.nodes
from jinja2.sandbox import ImmutableSandboxedEnvironment

EFFORTS = ["none", "off", "minimal", "low", "medium", "high", "xhigh", "max"]
ET = {"unset": None, "true": True, "false": False}
MESSAGES = [{"role": "user", "content": "What is 2+2?"}]


def raise_exception(msg):
    raise jinja2.exceptions.TemplateError(msg)


class GenerationTag(jinja2.ext.Extension):
    """{% generation %}...{% endgeneration %} as in transformers' AssistantTracker: renders its body."""
    tags = {"generation"}

    def parse(self, parser):
        lineno = next(parser.stream).lineno
        body = parser.parse_statements(["name:endgeneration"], drop_needle=True)
        return jinja2.nodes.Scope(body, lineno=lineno)


def make_env():
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True,
                                        extensions=[jinja2.ext.loopcontrols, GenerationTag])
    env.filters["tojson"] = lambda x, ensure_ascii=False, indent=None, separators=None, sort_keys=False: \
        json.dumps(x, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)
    env.globals["raise_exception"] = raise_exception
    env.globals["strftime_now"] = lambda fmt: datetime(2026, 12, 5).strftime(fmt)
    return env


def render(tpl, effort, et):
    kw = dict(messages=MESSAGES, add_generation_prompt=True, bos_token="<BOS>", eos_token="<EOS>")
    if effort is not None:
        kw["reasoning_effort"] = effort
    if et is not None:
        kw["enable_thinking"] = et
    try:
        return True, tpl.render(**kw)
    except Exception as e:  # template errors, and the odd template that needs other inputs
        return False, "%s: %s" % (type(e).__name__, str(e)[:300])


def classify(src, ok, out, base_ok, base, effort):
    if not ok:
        return {"kind": "error", "msg": out}
    if not base_ok:
        return {"kind": "level_only", "prompt": out}  # template fails without an effort
    if out == base:
        return {"kind": "default"}
    literal = re.search(r"""['"]%s['"]""" % re.escape(effort), src) is not None
    return {"kind": "level", "verbatim": (effort in out and not literal), "prompt": out}


def main():
    lc, outp = sys.argv[1], sys.argv[2]
    tdir = os.path.join(lc, "models/templates")
    env = make_env()
    rows = []
    for name in sorted(os.listdir(tdir)):
        if not name.endswith(".jinja"):
            continue
        src = open(os.path.join(tdir, name), encoding="utf-8").read()
        reads = sorted(set(re.findall(r"\b(reasoning_effort|enable_thinking|thinking_mode|reasoning_mode|thinking_budget|thinking)\b", src)))
        try:
            tpl = env.from_string(src)
        except Exception as e:
            rows.append({"template": name, "compile_error": str(e)[:200]})
            continue
        row = {"template": name, "reads": reads, "results": {}}
        for etk, et in list(ET.items()) + [("vllm", "vllm")]:
            res = {}
            for eff in [None] + EFFORTS:
                e2 = et if etk != "vllm" else (None if eff is None else eff != "none")
                res[eff or "(unset)"] = render(tpl, eff, e2)
            b_ok, base = res["(unset)"] if etk != "vllm" else res["(unset)"]
            cls = {"(unset)": {"kind": "base" if b_ok else "error", **({} if b_ok else {"msg": base})}}
            for eff in EFFORTS:
                ok, out = res[eff]
                cls[eff] = classify(src, ok, out, b_ok, base, eff)
            # group identical prompts
            for eff in EFFORTS:
                c = cls[eff]
                if c["kind"] in ("level", "level_only"):
                    c["same_as"] = [o for o in EFFORTS if o != eff and cls[o].get("prompt") == c["prompt"]]
            for eff in EFFORTS:
                cls[eff].pop("prompt", None)
            row["results"][etk] = cls
        rows.append(row)
    with open(outp, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("templates:", len(rows), "jinja2", jinja2.__version__)


if __name__ == "__main__":
    main()
