#!/usr/bin/env python3
"""A stand-in for vLLM v0.34.0's request handling around reasoning_effort, to test effortcheck.py
without a GPU. It copies, from the v0.34.0 source:
  - ChatCompletionRequest.reasoning_effort: Literal none|minimal|low|medium|high|xhigh|max, else HTTP 400
  - build_chat_params: chat_template_kwargs | {reasoning_effort}, enable_thinking = effort != "none"
    unless the request's chat_template_kwargs has enable_thinking
  - safe_apply_chat_template: a template exception -> HTTP 400 with the template's message
  - /tokenize (TokenizeChatRequest): renders with chat_template_kwargs only
Templates are rendered with render_templates.make_env() (the transformers environment).
usage: python3 -I mock_vllm.py <template.jinja> <port>
"""
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_templates import make_env

LITERAL = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
TPL = make_env().from_string(open(sys.argv[1], encoding="utf-8").read())


def render(msgs, kwargs):
    kw = dict(messages=msgs, add_generation_prompt=True, bos_token="<BOS>", eos_token="<EOS>")
    kw.update(kwargs)
    return TPL.render(**kw)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def err(self, msg):
        self.send(400, {"error": {"message": msg, "type": "BadRequestError", "code": 400}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ctk = dict(body.get("chat_template_kwargs") or {})
        if self.path == "/tokenize":
            try:
                p = render(body["messages"], ctk)
            except Exception as e:
                return self.err(str(e))
            return self.send(200, {"count": len(p), "tokens": [ord(c) for c in p], "max_model_len": 4096})
        if self.path == "/v1/chat/completions":
            eff = body.get("reasoning_effort")
            if eff is not None and eff not in LITERAL:
                return self.err("1 validation error for ChatCompletionRequest\nreasoning_effort\n  Input should be "
                                + ", ".join("'%s'" % x for x in LITERAL[:-1]) + " or 'max'")
            if eff is not None:
                if "enable_thinking" not in ctk:
                    ctk["enable_thinking"] = eff != "none"
                ctk["reasoning_effort"] = eff
            try:
                render(body["messages"], ctk)
            except Exception as e:
                return self.err(str(e))
            return self.send(200, {"choices": [{"message": {"role": "assistant", "content": "391"}}],
                                   "usage": {"completion_tokens": 1}})
        self.send(404, {"error": {"message": "Not Found"}})


HTTPServer(("127.0.0.1", int(sys.argv[2])), H).serve_forever()
