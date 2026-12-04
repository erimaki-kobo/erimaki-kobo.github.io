"""The signature of one tokenizer.json component (page.js has the same function)."""
ENUM_KEYS = ("prepend_scheme", "behavior", "direction", "strategy")
SEQ_KEY = {"normalizer": "normalizers", "pre_tokenizer": "pretokenizers", "decoder": "decoders", "post_processor": "processors"}


def merges_shape(m):
    if not isinstance(m, list):
        return "?"
    if not m:
        return "empty"
    if all(isinstance(x, str) for x in m):
        for x in m:
            p = x.split(" ")
            if len(p) != 2 or not p[0] or not p[1]:
                return "strings!"
        return "strings"
    if all(isinstance(x, list) for x in m):
        sp = False
        for x in m:
            if len(x) != 2 or not all(isinstance(y, str) for y in x):
                return "pairs!"
            if " " in x[0] or " " in x[1]:
                sp = True
        return "pairs+space" if sp else "pairs"
    return "?"


def cls(k, v, relaxed):
    if k == "merges":
        return merges_shape(v)
    if relaxed and (v is None or isinstance(v, (bool, int, float, str))):
        return "v"  # relaxed: any scalar
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return "n"
    if isinstance(v, str):
        return v if k in ENUM_KEYS else "s"
    if isinstance(v, list):
        return "a"
    if isinstance(v, dict):
        if k in ("pattern", "strategy") and len(v) == 1:
            return next(iter(v))
        return "o"
    return "?"


def sig(section, o, relaxed=False):
    if o is None:
        return section + "/null"
    if not isinstance(o, dict):
        return section + "/?"
    t = o.get("type") if isinstance(o.get("type"), str) else "(no type)"
    if section in ("truncation", "padding", "added_token"):
        t = ""
    parts = ["%s:%s" % (k, cls(k, o[k], relaxed)) for k in sorted(o) if not (k == "type" and t)]
    return "%s/%s{%s}" % (section, t, ",".join(parts))
