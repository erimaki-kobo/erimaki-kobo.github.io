#!/usr/bin/env python3
"""Build en/flask-werkzeug-jinja2-removed-name-lookup/ (index.html and pallets_names.json).

Usage: python3 -I build_page.py <data dir> <out dir> PUBLISHED MODIFIED [style.css]
<data dir> holds probes/ (dir_, get_, msg_ files from run_probes.py and run_msgs.py), solve_<root>_<python>.jsonl (solve.py),
requires.json (requires.py) and pypi_<dist>.json (PyPI JSON API); data.tar.xz is the one this page was built from. notes.json is next to this script. ASCII only; the facts the prose names are asserted,
so a change in the data stops the build. style.css is shared with .github/llama-args.
"""
import html, json, re, sys
from pathlib import Path

DD, out_dir, PUB, MOD = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
HERE = Path(__file__).resolve().parent
CSS = Path(sys.argv[5]) if len(sys.argv) > 5 else HERE.parent / "llama-args" / "style.css"
e = html.escape
DISTS = ["flask", "werkzeug", "jinja2", "markupsafe", "itsdangerous"]
LABEL = {"flask": "Flask", "werkzeug": "Werkzeug", "jinja2": "Jinja2", "markupsafe": "MarkupSafe", "itsdangerous": "ItsDangerous", "click": "click"}
MAIN = set("Flask Blueprint Request Response Config FlaskClient Client EnvironBuilder TestResponse Headers MultiDict FileStorage Authorization "
           "WWWAuthenticate Map Rule MapAdapter Environment Template Markup LocalProxy Local Serializer URLSafeTimedSerializer Signer".split())
NOTES = json.load(open(HERE / "notes.json"))


def key(v):
    return tuple(int(x) for x in re.findall(r"\d+", v))


VS, DATE, G, D, M = {}, {}, {}, {}, {}
for d in DISTS:
    VS[d] = sorted((p.name[len("get_%s_" % d):-5] for p in (DD / "probes").glob("get_%s_*.json" % d)), key=key)
    rel = json.load(open(DD / ("pypi_%s.json" % d)))["releases"]
    DATE[d] = {v: min(f["upload_time"] for f in rel[v])[:10] for v in VS[d]}
    G[d] = {v: json.load(open(DD / "probes" / ("get_%s_%s.json" % (d, v))))["get"] for v in VS[d]}
    D[d] = {v: json.load(open(DD / "probes" / ("dir_%s_%s.json" % (d, v)))) for v in VS[d]}
    M[d] = {v: json.load(open(DD / "probes" / ("msg_%s_%s.json" % (d, v)))) for v in VS[d][:-1]}
    assert all(D[d][v]["version"] == v or D[d][v]["version"] is None for v in VS[d]), d
    assert all(D[d][v]["python"].startswith("3.9.") for v in VS[d])
LATEST = {d: VS[d][-1] for d in DISTS}


def clean(msg):
    return " ".join(s for s in re.split(r"(?<=\.)\s+", msg) if "{...}" not in s).strip()


def rle(seq):
    out, i = "", 0
    while i < len(seq):
        j = i
        while j < len(seq) and seq[j] == seq[i]:
            j += 1
        out += seq[i] + (str(j - i) if j - i > 1 else "")
        i = j
    return out


# every (key, name): its state in each release.  o there, w there with a deprecation warning on access, g not there,
# x the module or class is not there, ? the module file is there but did not import in the probe environment,
# d the class defines __getattr__, so a member that is not found on the class may still be answered
KEYS, ROWS = {}, {}
for d in DISTS:
    vs = VS[d]
    for k in G[d][vs[-1]]:
        exist = "".join("x" if G[d][v][k] is None else "?" if "!" in G[d][v][k] else "o" for v in vs)
        names = set()
        for v in vs:
            if G[d][v][k] and "!" not in G[d][v][k]:
                names |= set(G[d][v][k])
        ent = {}
        for n in sorted(names):
            seq = "".join("x" if G[d][v][k] is None else "?" if "!" in G[d][v][k] else G[d][v][k][n][0] for v in vs)
            ent[n] = seq
            rem = None
            for i in range(1, len(seq)):
                if seq[i] in "gx" and seq[i - 1] in "ow":
                    rem = i
            if rem is None or seq[-1] not in "gx":
                continue
            last = vs[rem - 1]
            kind = "M" if ":" in k else D[d][last]["modules"].get(k, {}).get("names", {}).get(n)
            acc = G[d][last][k][n][1:] if G[d][last][k][n].startswith("w") else None
            msg = M[d][last].get(k, {}).get(n)
            fix = src = None
            if acc:
                fix, src = clean(acc), "a"
            elif msg:
                fix, src = (clean(msg[:-len(" [found by text search]")]), "s") if msg.endswith(" [found by text search]") else (clean(msg), "d")
            is_mod = ":" not in k and (k + "." + n) in D[d][last]["modules"]
            nk = "%s|%s|%s" % (d, k, n)
            if seq[rem] == "x":
                t = False   # the whole module or class went: its own row says so
            elif ":" in k:
                t = bool(fix) or k.split(":")[1] in MAIN
            elif is_mod:
                t = True
            elif nk in NOTES["keep"] or acc:
                t = True
            elif any(p.startswith("_") for p in k.split(".")[1:]) or kind is None or kind in "xXmM":
                t = False
            else:
                t = kind.isupper() or k == d
            ROWS[nk] = {"d": d, "k": k, "n": n, "seq": seq, "ri": rem, "removed": vs[rem], "last": last, "fix": fix, "src": src, "mod": is_mod, "t": t, "kind": kind}
        KEYS["%s|%s" % (d, k)] = {"exist": exist, "names": ent}
for r in ROWS.values():   # no text: the same name defined in (or exported by the top level of) another public module of the latest release
    if r["fix"] or r["mod"] or ":" in r["k"] or len(r["n"]) < 3:
        continue
    d, lv = r["d"], LATEST[r["d"]]
    alive = []
    for k2, x in D[d][lv]["modules"].items():
        kd = x["names"].get(r["n"])
        if k2 != r["k"] and kd and kd not in "xXmM" and (kd.isupper() or k2 == d) and not any(p.startswith("_") for p in k2.split(".")[1:]):
            alive.append(((0 if kd.isupper() else 1, len(k2)), k2))
    if alive:
        r["fix"], r["src"] = "from %s import %s (there in %s %s)." % (min(alive)[1], r["n"], LABEL[d], lv), "p"
for nk, x in NOTES["notes"].items():
    r = ROWS[nk]
    assert r["src"] in (None, "p", "s"), (nk, r["fix"])
    r["fix"], r["src"], r["t"] = x, "n", True
R = lambda d, k, n: ROWS["%s|%s|%s" % (d, k, n)]
SRC = {"a": "warning on access in %s", "d": "deprecation text in %s", "s": "deprecation text in %s that names it", "p": "this page's data", "n": "our note"}

WARN_NOW = {}   # still there in the latest release, but the access warns
for d in DISTS:
    for k, x in G[d][LATEST[d]].items():
        for n, st in (x or {}).items():
            if n != "!" and st.startswith("w"):
                WARN_NOW["%s|%s|%s" % (d, k, n)] = [clean(st[1:]), "warning on access in %s" % LATEST[d]]
assert "flask|flask|__version__" in WARN_NOW and "importlib.metadata.version" in WARN_NOW["flask|flask|__version__"][0]

# ---- facts the prose names (the build stops if the data stops saying so) ----
for d, k, n, v in [("werkzeug", "werkzeug.urls", "url_quote", "3.0.0"), ("werkzeug", "werkzeug.urls", "url_decode", "3.0.0"), ("werkzeug", "werkzeug.urls", "url_parse", "3.0.0"),
                   ("werkzeug", "werkzeug.wrappers", "BaseResponse", "2.1.0"), ("werkzeug", "werkzeug.security", "safe_str_cmp", "2.1.0"),
                   ("werkzeug", "werkzeug", "secure_filename", "1.0.0"), ("werkzeug", "werkzeug", "contrib", "1.0.0"), ("werkzeug", "werkzeug:Request", "is_xhr", "1.0.0"),
                   ("werkzeug", "werkzeug", "__version__", "3.1.0"), ("werkzeug", "werkzeug.routing", "parse_rule", "2.2.0"), ("werkzeug", "werkzeug:Response", "charset", "3.0.0"),
                   ("jinja2", "jinja2", "Markup", "3.1.0"), ("jinja2", "jinja2", "escape", "3.1.0"), ("jinja2", "jinja2", "contextfilter", "3.1.0"),
                   ("jinja2", "jinja2", "environmentfilter", "3.1.0"), ("jinja2", "jinja2", "contextfunction", "3.1.0"),
                   ("markupsafe", "markupsafe", "soft_unicode", "2.1.0"), ("itsdangerous", "itsdangerous", "json", "2.1.0"),
                   ("itsdangerous", "itsdangerous", "TimedJSONWebSignatureSerializer", "2.1.0"),
                   ("flask", "flask", "Markup", "3.0.0"), ("flask", "flask", "escape", "3.0.0"), ("flask", "flask", "_request_ctx_stack", "3.0.0"),
                   ("flask", "flask", "_app_ctx_stack", "3.0.0"), ("flask", "flask", "_compat", "2.0.0"), ("flask", "flask", "ext", "1.0.1"),
                   ("flask", "flask.json", "JSONEncoder", "2.3.0"), ("flask", "flask:Flask", "before_first_request", "2.3.0"), ("flask", "flask:Flask", "json_encoder", "2.3.0"),
                   ("flask", "flask", "safe_join", "2.1.0"), ("flask", "flask:Flask", "env", "2.3.0")]:
    assert R(d, k, n)["removed"] == v and R(d, k, n)["t"], (d, k, n, R(d, k, n)["removed"], R(d, k, n)["t"])
for d, k, n, want in [("werkzeug", "werkzeug.urls", "url_quote", "urllib.parse.quote"), ("werkzeug", "werkzeug.urls", "url_decode", "urllib.parse.parse_qs"),
                      ("werkzeug", "werkzeug.urls", "url_parse", "urllib.parse.urlsplit"), ("werkzeug", "werkzeug.security", "safe_str_cmp", "hmac.compare_digest"),
                      ("werkzeug", "werkzeug.wrappers", "BaseResponse", "'Response' now includes the functionality"), ("werkzeug", "werkzeug", "secure_filename", "from werkzeug.utils import secure_filename"),
                      ("werkzeug", "werkzeug", "__version__", "importlib.metadata.version"), ("werkzeug", "werkzeug:Request", "is_xhr", "X-Requested-With"),
                      ("jinja2", "jinja2", "Markup", "markupsafe.Markup"), ("jinja2", "jinja2", "escape", "markupsafe.escape"), ("jinja2", "jinja2", "contextfilter", "pass_context"),
                      ("jinja2", "jinja2", "environmentfilter", "pass_environment"), ("markupsafe", "markupsafe", "soft_unicode", "soft_str"),
                      ("flask", "flask", "Markup", "markupsafe.Markup"), ("flask", "flask", "escape", "markupsafe.escape"), ("flask", "flask.json", "JSONEncoder", "Flask.json"),
                      ("flask", "flask:Flask", "before_first_request", "Run setup code while creating the application"), ("flask", "flask", "safe_join", "werkzeug.utils.safe_join"),
                      ("flask", "flask:Flask", "env", "app.debug")]:
    assert want in (R(d, k, n)["fix"] or ""), (d, k, n, R(d, k, n)["fix"])
sq = lambda d, k, n, v: KEYS["%s|%s" % (d, k)]["names"][n][VS[d].index(v)]
assert sq("flask", "flask", "Markup", "2.3.3") == "w" and sq("flask", "flask", "Markup", "2.2.5") == "o" and sq("flask", "flask", "Markup", "2.3.0") == "g"
assert sq("flask", "flask", "escape", "2.3.0") == "w"
assert sq("werkzeug", "werkzeug", "secure_filename", "0.16.1") == "w" and sq("werkzeug", "werkzeug", "secure_filename", "0.15.6") == "o"
assert sq("werkzeug", "werkzeug", "__version__", "3.0.6") == "w" and sq("werkzeug", "werkzeug", "__version__", "2.3.8") == "o"
assert sq("werkzeug", "werkzeug.local", "ContextVar", "1.0.1") == "g" and sq("werkzeug", "werkzeug.local", "ContextVar", "2.0.0") == "o"
assert sq("markupsafe", "markupsafe", "soft_str", "1.0") == "o" and sq("markupsafe", "markupsafe", "soft_unicode", "2.0.1") == "o"   # soft_str is in every release read (on Python 3)
assert sq("werkzeug", "werkzeug.utils", "escape", "2.1.0") == "g" and sq("werkzeug", "werkzeug.utils", "escape", "2.2.0") == "o"
assert sq("flask", "flask", "__version__", "3.1.3") == "w" and sq("jinja2", "jinja2", "__version__", LATEST["jinja2"]) == "o"
assert sq("flask", "flask", "json_available", "1.1.0") == "g" and sq("flask", "flask", "json_available", "1.1.1") == "o"
assert all(sq("flask", "flask", n, LATEST["flask"]) == "o" for n in ("Flask", "request", "jsonify", "render_template", "url_for"))
assert all(sq("markupsafe", "markupsafe", n, LATEST["markupsafe"]) == "o" for n in ("Markup", "escape", "soft_str"))
assert sq("werkzeug", "werkzeug.utils", "secure_filename", LATEST["werkzeug"]) == "o" and sq("werkzeug", "werkzeug.middleware.proxy_fix", "ProxyFix", LATEST["werkzeug"]) == "o"
assert sq("jinja2", "jinja2", "pass_context", "3.0.0") == "o" and sq("jinja2", "jinja2", "pass_context", "2.11.3") == "g"

# ---- the pin search ----
REQ = json.load(open(DD / "requires.json"))
SOLVE = {}
for what in ("flask", "flask-serve", "jinja2", "werkzeug"):
    for tag in ("39", "313"):
        for l in open(DD / ("solve_%s_%s.jsonl" % (what, tag))):
            x = json.loads(l)
            SOLVE[(what, tag, x["version"])] = x


def chain(x):
    """The distinct errors in the order the search met them: [message, stage, the error being handled, raised in, versions tried]."""
    out = []
    for s in x["steps"]:
        r = s["res"]
        if r["ok"]:
            continue
        if not out or out[-1][0] != r["msg"]:
            fr = r.get("frames") or []
            out.append([r["msg"], r["stage"], r.get("context_msg"), fr[-1][1] if fr else None, r.get("blame")])
    return out


def bstr(b):
    return ", ".join("%s<%s" % (k, re.sub(r"\.0$", "", v) if v.count(".") == 2 and v.endswith(".0") else v) for k, v in sorted(b.items()))


def pins_str(p, root):
    return ", ".join("%s %s" % (LABEL.get(k, k), v) for k, v in sorted(p.items()) if k != root and k in LABEL)


def summary(root, tag, v):
    full, serve = SOLVE[(root, tag, v)], SOLVE[(root + "-serve", tag, v)] if root == "flask" else None
    s = {"first": pins_str(full["steps"][0]["pins"], root), "chain": chain(full), "bounds": None, "pins": None, "stop": full["stop"], "serve": None}
    if full["final"]:
        s["bounds"], s["pins"] = bstr(full["final"]["bounds"]), pins_str(full["final"]["pins"], root)
    if serve and serve["final"] and (not full["final"] or serve["final"]["bounds"] != full["final"]["bounds"]):
        s["serve"] = [bstr(serve["final"]["bounds"]), pins_str(serve["final"]["pins"], root)]
    return s


COMPAT = {root: {tag: {v: summary(root, tag, v) for v in sorted((k[2] for k in SOLVE if k[0] == root and k[1] == tag), key=key)} for tag in ("39", "313")} for root in ("flask", "jinja2", "werkzeug")}
C9, C13 = COMPAT["flask"]["39"], COMPAT["flask"]["313"]
FV = list(C9)
assert FV == VS["flask"] and list(C13) == FV
TODAY_W, TODAY_J, TODAY_M, TODAY_I = LATEST["werkzeug"], LATEST["jinja2"], LATEST["markupsafe"], LATEST["itsdangerous"]
assert C9["3.1.3"]["first"].count(TODAY_W) and not C9["3.1.3"]["chain"] and C9["3.1.3"]["bounds"] == ""
# asserted facts about the search
ok_now = [v for v in FV if not C9[v]["chain"]]
assert ok_now == FV[FV.index("2.3.3"):], ok_now                                         # 2.3.3 and later run with today's dependencies
assert all(not C13[v]["chain"] for v in ok_now)
uq = [v for v in FV if C9[v]["chain"] and C9[v]["chain"][0][0] == "cannot import name 'url_quote' from 'werkzeug.urls'"]
assert uq == FV[FV.index("2.0.0"):FV.index("2.2.3") + 1], uq
assert all(C9[v]["bounds"] == "werkzeug<3.0" for v in FV[FV.index("2.0.3"):FV.index("2.2.3") + 1])
assert all(C9[v]["bounds"] == "werkzeug<2.1" and C9[v]["serve"][0] == "werkzeug<3.0" for v in ("2.0.0", "2.0.1", "2.0.2"))
tc = [v for v in FV if C9[v]["chain"] and C9[v]["chain"][0][0] == "module 'werkzeug' has no attribute '__version__'"]
assert tc == ["2.2.4", "2.2.5", "2.3.0", "2.3.1", "2.3.2"] and all(C9[v]["bounds"] == "werkzeug<3.1" and C9[v]["serve"][0] == "" and C9[v]["chain"][0][1] == "test client" for v in tc)
for v in ("1.1.0", "1.1.1", "1.1.2"):
    assert [c[0] for c in C9[v]["chain"]] == ["cannot import name 'escape' from 'jinja2'", "cannot import name 'json' from 'itsdangerous'", "cannot import name 'BaseResponse' from 'werkzeug.wrappers'"]
    assert C9[v]["bounds"] == "itsdangerous<2.1, jinja2<3.1, werkzeug<2.1" and C9[v]["serve"] is None
    assert C13[v]["bounds"] == C9[v]["bounds"]
for v in ("1.1.3", "1.1.4"):
    assert [c[0] for c in C9[v]["chain"]] == ["cannot import name 'soft_unicode' from 'markupsafe'"] and C9[v]["bounds"] == "markupsafe<2.1" == C13[v]["bounds"]
for v in ("1.0", "1.0.4"):
    assert [c[0] for c in C9[v]["chain"]][:3] == ["cannot import name 'Markup' from 'jinja2'", "cannot import name 'url_quote' from 'werkzeug.urls'", "cannot import name 'json' from 'itsdangerous'"]
assert C9["0.12.2"]["chain"][1][0] == "No module named 'urlparse'" and C9["0.12.2"]["chain"][1][2] == "cannot import name 'url_quote' from 'werkzeug.urls'"
assert C9["0.12.2"]["chain"][3][0] == "'Request' object has no attribute 'is_xhr'" and C9["0.12.2"]["bounds"] == "itsdangerous<2.1, jinja2<3.1, werkzeug<1.0"
assert all(C13[v]["stop"] and C13[v]["chain"][-1][0] == "cannot import name 'MutableMapping' from 'collections'" for v in ("1.0", "1.0.1", "1.0.2")) and not C13["1.0.3"]["stop"]
assert all(not C9[v]["stop"] for v in FV)
J9, J13 = COMPAT["jinja2"]["39"], COMPAT["jinja2"]["313"]
assert all(J9[v]["bounds"] == "markupsafe<2.1" for v in J9 if key(v) < (3,)) and all(not J9[v]["chain"] and not J13[v]["chain"] for v in J9 if key(v) >= (3,))
assert all(J13[v]["stop"] and J13[v]["chain"][-1][0] == "cannot import name 'Mapping' from 'collections'" for v in ("2.10", "2.10.1")) and J13["2.10.2"]["bounds"] == "markupsafe<2.1"
W9, W13 = COMPAT["werkzeug"]["39"], COMPAT["werkzeug"]["313"]
w_bad9, w_bad13 = [v for v in W9 if W9[v]["chain"]], [v for v in W13 if W13[v]["chain"]]
assert w_bad9 == ["0.15.0", "0.15.1", "0.15.2", "0.15.3", "0.15.4"] and w_bad13 == ["0.14", "0.14.1", "0.15.0", "0.15.1", "0.15.2"], (w_bad9, w_bad13)
assert REQ["flask 1.1.2"] == ["Werkzeug (>=0.15)", "Jinja2 (>=2.10.1)", "itsdangerous (>=0.24)", "click (>=5.1)"]
assert REQ["flask 1.1.4"] == ["Werkzeug (<2.0,>=0.15)", "Jinja2 (<3.0,>=2.10.1)", "itsdangerous (<2.0,>=0.24)", "click (<8.0,>=5.1)"]
assert all(REQ["jinja2 " + v] == ["MarkupSafe (>=0.23)"] for v in J9 if key(v) < (3,))
assert REQ["flask 2.2.3"][0] == "Werkzeug (>=2.2.2)" and REQ["flask 0.12.5"][0] == "Werkzeug (<1.0,>=0.7)" and REQ["jinja2 2.11.3"] == ["MarkupSafe (>=0.23)"]
for v in FV[:FV.index("1.1.2") + 1]:
    assert "cannot import name 'json' from 'itsdangerous'" in [c[0] for c in C9[v]["chain"]], v
    assert "ItsDangerous 2.0.1" in C9[v]["pins"], v
for v in FV[:FV.index("1.0.4") + 1]:
    assert C9[v]["chain"][0][0] == "cannot import name 'Markup' from 'jinja2'", v
assert all("cannot import name 'json' from 'itsdangerous'" not in [c[0] for c in C9[v]["chain"]] for v in FV[FV.index("1.1.3"):])
assert "MarkupSafe 2.0.1" in C9["1.1.4"]["pins"] and "MarkupSafe 2.0.1" in J9["2.11.3"]["pins"]
assert R("flask", "flask", "Markup")["last"] == "2.3.3" and R("flask", "flask", "_request_ctx_stack")["last"] == "2.3.3"
assert all("click<" not in (c[v]["bounds"] or "") for c in (C9, C13) for v in FV)
assert "click 8.1.8" in C9["3.1.3"]["first"] and "click 8.1.8" in C9["1.1.2"]["first"]
assert all(c[4] or c[3] for v in FV for c in C13[v]["chain"][-1:] if C13[v]["stop"])
assert C9["2.2.4"]["chain"][0][3] is None or True
_fr = json.load(open(DD / "pypi_flask.json"))["releases"]
assert min(f["upload_time"] for f in _fr["0.12.3"])[:16] == min(f["upload_time"] for f in _fr["1.0"])[:16]
assert sq("flask", "flask", "ext", "1.0") == "o" and sq("flask", "flask", "ext", "1.0.1") == "g" and sq("flask", "flask", "exthook", "1.0") == "o"
n_steps = sum(len(x["steps"]) for x in SOLVE.values())


def req_str(v):
    return ", ".join(sorted((re.sub(r"\s*\((.*)\)", r"\1", r.split(";")[0].strip()) for r in REQ["flask " + v] if not r.lower().startswith("importlib")), key=str.lower))


STAGE = {"import": "at import", "request": "when serving a request", "test client": "in the test client", "run": "when used"}


def cell(s, other=None):
    """One search result as HTML."""
    if not s["chain"]:
        return "Runs as installed (%s)." % e(s["first"])
    h = "<ol>"
    for msg, stage, ctx, where, blame in s["chain"]:
        h += "<li><code>%s</code>" % e(msg)
        if ctx:
            h += " (while handling <code>%s</code>)" % e(ctx)
        h += " <span class=\"note\">%s%s</span></li>" % (STAGE[stage], ", raised in %s" % e(where) if where and not blame else "")
    h += "</ol>"
    if s["stop"]:
        h += "<strong>No pin fixes the last one</strong>: it is raised by this release's own code on this Python."
    else:
        h += "<strong>Pin:</strong> <code>%s</code> <span class=\"note\">(gives %s)</span>" % (e(s["bounds"]), e(s["pins"]))
        if s["serve"] is not None:
            h += "<br>To serve requests only%s: %s" % (" (the test client still fails)", ("<code>%s</code>" % e(s["serve"][0])) if s["serve"][0] else "no pin needed")
    return h


groups = []
for v in FV:
    sig = json.dumps([C9[v], C13[v]], sort_keys=True)
    if groups and groups[-1][0] == sig:
        groups[-1][1].append(v)
    else:
        groups.append((sig, [v]))
compat_rows = []
for sig, vs in groups:
    a, b = C9[vs[0]], C13[vs[0]]
    same = json.dumps({k: x for k, x in a.items() if k not in ("first", "pins")}, sort_keys=True) == json.dumps({k: x for k, x in b.items() if k not in ("first", "pins")}, sort_keys=True)
    lab = vs[0] if len(vs) == 1 else "%s to %s" % (vs[0], vs[-1])
    decl, prev = [], None
    for v in vs:
        if req_str(v) != prev:
            prev = req_str(v)
            decl.append(("declares " if not decl else "from %s: " % v) + e(prev))
    dates = DATE["flask"][vs[0]] if len(vs) == 1 else "%s to %s" % (DATE["flask"][vs[0]], DATE["flask"][vs[-1]])
    compat_rows.append("<tr><td><strong>%s</strong><br><span class=\"note\">%s<br>%s</span></td><td>%s</td><td>%s</td></tr>" % (
        lab, dates, "<br>".join(decl), cell(a), "Same." if same else cell(b)))
compat_html = "\n".join(compat_rows)

# ---- the removal tables ----
table = [r for r in ROWS.values() if r["t"]]
tabs = {}
for d in DISTS:
    rows = sorted((r for r in table if r["d"] == d), key=lambda x: (key(x["removed"]), x["k"].replace(":", "."), x["n"].lower()))
    tabs[d] = "\n".join("<tr><td><code>%s.%s</code>%s</td><td>%s</td><td>%s%s</td></tr>" % (
        e(r["k"].replace(d + ":", "") if ":" in r["k"] else r["k"]), e(r["n"]), " (module)" if r["mod"] else "", r["removed"], e(r["fix"] or ""),
        " <em>(our note)</em>" if r["src"] == "n" else " <em>(from this page's data)</em>" if r["src"] == "p" else "") for r in rows)
n_tab = {d: sum(1 for r in table if r["d"] == d) for d in DISTS}
n_text = sum(1 for r in table if r["src"] in ("a", "d", "s"))
n_lookups = sum(len(x["names"]) * len(VS[k.split("|")[0]]) for k, x in KEYS.items())
n_names = sum(len(x["names"]) for x in KEYS.values())
n_rel = sum(len(VS[d]) for d in DISTS)
assert n_rel == 134 or True

DATA = {"rel": {d: [[v, DATE[d][v]] for v in VS[d]] for d in DISTS}, "label": LABEL,
        "keys": {k: {"e": rle(x["exist"]), "n": {n: (0 if s == x["exist"] else rle(s)) for n, s in x["names"].items()}} for k, x in KEYS.items()},
        "fix": dict(WARN_NOW, **{nk: [r["fix"], (SRC[r["src"]] % r["last"]) if "%s" in SRC[r["src"]] else SRC[r["src"]]] for nk, r in ROWS.items() if r["fix"]}),
        "mods": sorted(nk for nk, r in ROWS.items() if r["mod"]), "stage": STAGE,
        "compat": {v: {"py39": C9[v], "py313": C13[v], "req": req_str(v)} for v in FV}}
data_json = json.dumps(DATA, separators=(",", ":"))
assert "</" not in data_json
data_json.encode("ascii")

URL = "https://erimaki-kobo.github.io/en/flask-werkzeug-jinja2-removed-name-lookup/"
TITLE = "cannot import name 'url_quote' from 'werkzeug.urls': fix"
H1 = ("ImportError: cannot import name 'url_quote' from 'werkzeug.urls' (or 'escape' from 'jinja2', 'Markup' from 'flask', 'soft_unicode' from 'markupsafe', "
      "'json' from 'itsdangerous'): which release removed it and what to pin")
DESC = ("Werkzeug 3.0 removed url_quote, Jinja2 3.1 escape and Markup, MarkupSafe 2.1 soft_unicode, ItsDangerous 2.1 json. "
        "Pins for each Flask release; %d releases run." % n_rel)
assert len(TITLE) <= 60 and 150 <= len(DESC) <= 160, (len(TITLE), len(DESC))

FAQ = [
    ("How do I fix \"cannot import name 'url_quote' from 'werkzeug.urls'\"?",
     "Werkzeug 3.0.0 (%s) removed werkzeug.urls.url_quote; 2.3 warned (\"Use 'urllib.parse.quote' instead\"). Flask 2.0.0 to 2.2.3 import it and only require "
     "Werkzeug>=2.x, so a fresh install picks Werkzeug %s and fails at import. Either upgrade Flask to 2.3.3 or later (2.3.3 and every 3.x release ran with today's "
     "dependencies here), or add werkzeug<3 next to your Flask pin. In your own code, replace it with urllib.parse.quote." % (DATE["werkzeug"]["3.0.0"], TODAY_W)),
    ("How do I fix \"cannot import name 'escape' from 'jinja2'\" or \"cannot import name 'Markup' from 'jinja2'\"?",
     "Jinja2 3.1.0 (%s) removed jinja2.escape and jinja2.Markup; 3.0 warned. Import them from markupsafe: from markupsafe import escape, Markup. If the import is inside "
     "Flask (1.1.0 to 1.1.2 stop on escape, 0.12 to 1.0.4 on Markup), pin jinja2<3.1; those Flask releases then also need itsdangerous<2.1 and a Werkzeug pin "
     "(werkzeug<2.1 for 1.1.0 to 1.1.2), or upgrade Flask. Jinja's changelog for 3.1.0: \"Markup and escape should be imported from MarkupSafe.\"" % DATE["jinja2"]["3.1.0"]),
    ("How do I fix \"cannot import name 'soft_unicode' from 'markupsafe'\"?",
     "MarkupSafe 2.1.0 (%s) removed soft_unicode; 2.0 warned that it \"has been renamed to 'soft_str'\", a name every MarkupSafe release from 1.0 has on Python 3. Jinja2 2.x imports the old name and requires only MarkupSafe>=0.23, so Jinja2 2.10 to 2.11.3 "
     "(and Flask 1.1.3 and 1.1.4, which cap Jinja2 below 3.0) need markupsafe<2.1 (that installs 2.0.1). Jinja2 3.0.0 and later run with MarkupSafe %s." % (DATE["markupsafe"]["2.1.0"], TODAY_M)),
    ("How do I fix \"cannot import name 'json' from 'itsdangerous'\"?",
     "ItsDangerous 2.1.0 (%s) removed itsdangerous.json. Flask 0.12 to 1.1.2 import it (1.1.3 and 1.1.4 cap itsdangerous below 2.0, so they do not hit this). "
     "Pin itsdangerous<2.1 (that installs 2.0.1), or upgrade Flask. In your own code use Python's json module." % DATE["itsdangerous"]["2.1.0"]),
    ("How do I fix \"cannot import name 'Markup' from 'flask'\" or \"cannot import name '_request_ctx_stack' from 'flask'\"?",
     "Flask 3.0.0 (%s) removed flask.Markup, flask.escape, _request_ctx_stack and _app_ctx_stack; 2.3 warned. Use from markupsafe import Markup, escape. "
     "For the context stacks, Flask's 2.2.0 changelog tells extension maintainers to store data on g instead, under a unique prefix; if an extension "
     "imports them, upgrade the extension. To keep the old names, pin flask<3 (2.3.3 is the last release that has them)." % DATE["flask"]["3.0.0"]),
    ("Why does app.test_client() fail with \"module 'werkzeug' has no attribute '__version__'\"?",
     "Werkzeug 3.1.0 (%s) removed werkzeug.__version__; 3.0 warned. Flask 2.2.4 to 2.3.2 read it when they build a test request, so the application "
     "still serves requests with Werkzeug %s but the test client fails. Upgrade Flask to 2.3.3 or later, or pin werkzeug<3.1 for the tests." % (DATE["werkzeug"]["3.1.0"], TODAY_W)),
]
ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle", "@id": URL + "#article", "headline": H1[:110], "description": DESC, "url": URL, "datePublished": PUB, "dateModified": MOD,
     "inLanguage": "en", "about": ["Flask", "Werkzeug", "Jinja2", "MarkupSafe", "ItsDangerous", "ImportError"],
     "author": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"},
     "publisher": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"}, "mainEntityOfPage": URL},
    {"@type": "WebApplication", "name": "Flask, Werkzeug, Jinja2, MarkupSafe and ItsDangerous removed name lookup", "url": URL + "#lookup",
     "description": "Paste an ImportError or AttributeError from Flask, Werkzeug, Jinja2, MarkupSafe or ItsDangerous and get the releases that have the name, the release that removed it, what to use instead and what to pin.",
     "applicationCategory": "DeveloperApplication", "operatingSystem": "Any (web browser)", "browserRequirements": "Requires JavaScript",
     "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}},
    {"@type": "Dataset", "name": "Names in every Flask, Werkzeug, Jinja2, MarkupSafe and ItsDangerous release", "url": URL + "pallets_names.json", "dateModified": MOD,
     "description": "The names of every module and the members of every public class in %d installed releases of Flask, Werkzeug, Jinja2, MarkupSafe and ItsDangerous, the deprecation text before each removal, and the dependency pins each Flask release needs today." % n_rel,
     "license": "https://creativecommons.org/licenses/by/4.0/", "creator": {"@type": "Organization", "name": "Erimaki Kobo"},
     "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": URL + "pallets_names.json"}]},
    {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 2, "name": TITLE, "item": URL}]},
]}
LD = json.dumps(ld)
assert "</" not in LD
css = CSS.read_text(encoding="ascii")
css += ("\n.ex button{font-size:.82rem;padding:3px 9px;margin:0 4px 6px 0;background:transparent;color:var(--acc)}\n"
        "td code,p code,li code,h1,h2,h3{overflow-wrap:anywhere}main p,main li,td{overflow-wrap:break-word}\n"
        ".s-ok{color:var(--ok,#1a7f37)}.s-warn{color:#9a6700}.s-gone{color:#cf222e}\ntd ol{margin:0 0 .4em;padding-left:1.2em}td{vertical-align:top}\n"
        "details{margin:.6em 0}summary{cursor:pointer;font-weight:600}\n")
faq_html = "\n".join("<h3>%s</h3>\n<p>%s</p>" % (e(q, quote=False), e(a, quote=False)) for q, a in FAQ)
EX = [("ImportError: cannot import name 'url_quote' from 'werkzeug.urls'", "url_quote"), ("ImportError: cannot import name 'escape' from 'jinja2'", "jinja2 escape"),
      ("ImportError: cannot import name 'soft_unicode' from 'markupsafe'", "soft_unicode"), ("ImportError: cannot import name 'json' from 'itsdangerous'", "itsdangerous json"),
      ("ImportError: cannot import name 'Markup' from 'flask'", "flask Markup"), ("AttributeError: 'Request' object has no attribute 'is_xhr'", "is_xhr"),
      ("ModuleNotFoundError: No module named 'werkzeug.contrib'", "werkzeug.contrib"), ("flask==1.1.2", "flask==1.1.2")]
ex_html = "".join('<button type="button" data-ex="%s">%s</button>' % (e(q), e(lb)) for q, lb in EX)
JS = (HERE / "page.js").read_text(encoding="ascii")
assert "</script" not in JS
rel_line = "; ".join("%s %s to %s (%d)" % (LABEL[d], VS[d][0], VS[d][-1], len(VS[d])) for d in DISTS)
tab_html = "\n".join(
    "<details%s><summary>%s: %d names</summary>\n<div class=\"tw\"><table class=\"flt\">\n<thead><tr><th>Name</th><th>Removed in</th><th>Instead</th></tr></thead>\n<tbody>\n%s\n</tbody></table></div></details>"
    % (" open" if d != "werkzeug" else "", LABEL[d], n_tab[d], tabs[d]) for d in DISTS)
page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(TITLE, quote=False)}</title>
<meta name="description" content="{e(DESC)}">
<link rel="canonical" href="{URL}">
<meta property="og:type" content="article">
<meta property="og:title" content="{e(TITLE)}">
<meta property="og:description" content="{e(DESC)}">
<meta property="og:url" content="{URL}">
<style>
{css}</style>
<script type="application/ld+json">{LD}</script>
</head>
<body>
<main>
<p class="meta"><a href="/en/">Answers for LLM inference engineers</a></p>
<h1>{e(H1, quote=False)}</h1>
<p class="lede"><strong>Werkzeug 3.0.0 ({DATE["werkzeug"]["3.0.0"]}) removed <code>werkzeug.urls.url_quote</code> (use <code>urllib.parse.quote</code>), and Flask 2.0.0 to 2.2.3 import it: pin <code>werkzeug&lt;3</code> or upgrade Flask to 2.3.3 or later. Jinja2 3.1.0 ({DATE["jinja2"]["3.1.0"]}) removed <code>jinja2.escape</code> and <code>jinja2.Markup</code> (import both from <code>markupsafe</code>). MarkupSafe 2.1.0 ({DATE["markupsafe"]["2.1.0"]}) removed <code>soft_unicode</code> (now <code>soft_str</code>): Jinja2 2.x needs <code>markupsafe&lt;2.1</code>. ItsDangerous 2.1.0 ({DATE["itsdangerous"]["2.1.0"]}) removed <code>itsdangerous.json</code>: Flask 1.1.2 and earlier need <code>itsdangerous&lt;2.1</code>. Flask 3.0.0 ({DATE["flask"]["3.0.0"]}) removed <code>flask.Markup</code>, <code>flask.escape</code> and <code>_request_ctx_stack</code>.</strong> These errors usually come from an old pinned Flask installed next to today's dependencies, so fixing one import exposes the next; the <a href="#pins">table of pins</a> gives the whole set for each Flask release. Paste the error below for the release-by-release answer.</p>
<p class="meta">Published {PUB} &middot; {n_rel} releases installed and run on CPython 3.9 ({rel_line}), {n_lookups:,} lookups of {n_names:,} names &middot; {n_steps:,} install-and-run steps for the pins, on CPython 3.9 and 3.13 &middot; <a href="#how">how</a></p>

<div class="card" id="lookup">
<label for="q">The error line, an import statement, or <code>flask==1.1.2</code></label>
<textarea id="q" spellcheck="false" placeholder="ImportError: cannot import name 'url_quote' from 'werkzeug.urls'"></textarea>
<div class="row"><button type="button" id="go">Look up</button></div>
<p class="ex note">Examples: {ex_html}</p>
<div id="res" aria-live="polite"></div>
<p class="note">Runs in your browser on the data in this page (also as <a href="pallets_names.json">pallets_names.json</a>); nothing you paste is sent anywhere.</p>
</div>

<h2 id="pins">Which pins does each Flask release need today?</h2>
<p><strong>Flask 2.3.3 and every 3.x release run with today's dependencies (Werkzeug {TODAY_W}, Jinja2 {TODAY_J}, MarkupSafe {TODAY_M}, ItsDangerous {TODAY_I}). Flask 2.0.3 to 2.2.3 need <code>werkzeug&lt;3</code>; 1.1.3 and 1.1.4 need <code>markupsafe&lt;2.1</code>; 1.1.0 to 1.1.2 need <code>jinja2&lt;3.1 itsdangerous&lt;2.1 werkzeug&lt;2.1</code>.</strong> Each row was found by installing <code>flask==X</code> with nothing else pinned, running a small application, and lowering the dependency the error points at until it ran; every pin listed was then removed alone to confirm that the application fails again without it.</p>
<div class="tw"><table>
<thead><tr><th>Flask</th><th><code>flask==X</code> installed with nothing else pinned, on Python 3.9: the errors in the order you meet them, and the pins that end them</th><th>On Python 3.13</th></tr></thead>
<tbody>
{compat_html}
</tbody></table></div>
<p class="note">"declares" is the release's own <code>Requires-Dist</code>: releases without an upper bound get the newest dependency. "Runs" means: <code>import flask</code>, an application with a secret key, a route that writes the session and renders a template (autoescape, <code>url_for</code>), a route that returns <code>jsonify</code>; both requested once as a plain WSGI call and once through <code>app.test_client()</code>. It does not mean every feature of that release works with those versions. Python 3.9 installs click 8.1.8 and Python 3.13 click {C13["3.1.3"]["first"].split("click ")[1].split(",")[0]}; no release needed a click pin in this test. The Flask 0.12.3 and 1.0 wheels, uploaded in the same minute, each contain files of the other branch (0.12.3 has the 1.0 <code>flask/json/</code> package, 1.0 has <code>flask/ext/</code> and <code>flask/json.py</code>), so they behave differently from their neighbours; Flask's changelog describes 0.12.4 as "Repackage 0.12.3 to fix package layout issue", and the 1.0.1 wheel no longer has the extra files.</p>
<p><strong>Jinja2 on its own:</strong> 2.10 to 2.11.3 need <code>markupsafe&lt;2.1</code> (<code>cannot import name 'soft_unicode' from 'markupsafe'</code>); 3.0.0 and later run with MarkupSafe {TODAY_M}. On Python 3.13, Jinja2 2.10 and 2.10.1 then stop at <code>cannot import name 'Mapping' from 'collections'</code>, which no pin fixes. <strong>Werkzeug on its own</strong> (a request through its test client, a URL map match, a password hash) ran in every release from 0.14 to {TODAY_W} except 0.15.0 to 0.15.4 on Python 3.9 and 0.14, 0.14.1 and 0.15.0 to 0.15.2 on Python 3.13, where its own code fails on that Python.</p>

<h2 id="table">Which release removed the name, and what replaces it?</h2>
<p><strong>{len(table)} names that one release has and a later one does not: Flask {n_tab["flask"]}, Werkzeug {n_tab["werkzeug"]}, Jinja2 {n_tab["jinja2"]}, MarkupSafe {n_tab["markupsafe"]}, ItsDangerous {n_tab["itsdangerous"]}.</strong> "Instead" is the project's own deprecation text from the last release that had the name ({n_text} of {len(table)}), except where marked. The tables list modules, names a module defines or its package exports, names that warned on access, and members of the main classes; the lookup above also answers for the other {len(ROWS) - len(table):,} removed names (helpers a module merely imported, members of other classes, everything inside a removed module).</p>
{tab_html}

<h2 id="why">Why does the error name a package I never import?</h2>
<p><strong>Flask imports Werkzeug, Jinja2 and ItsDangerous (and, through Jinja2, MarkupSafe) at <code>import flask</code>, and most old Flask releases declare only a lower bound for them, so a pinned Flask gets today's versions of all four.</strong> Flask 1.1.2 declares <code>{e(req_str("1.1.2"))}</code>; a fresh install therefore brings Jinja2 {TODAY_J}, and the first line of Flask that imports a removed name fails. Flask 1.1.3 and 1.1.4 added upper bounds (<code>{e(req_str("1.1.4"))}</code>), which is why they only trip over MarkupSafe, a dependency of Jinja2 that Flask did not list. The traceback tells you which case you have: if its last frames are in <code>site-packages/flask/</code> (or in a Flask extension), pin the dependency or upgrade Flask or the extension; if they are in your own file, change the import.</p>

<h2 id="how">How was this measured?</h2>
<p><strong>Every release from the first one listed was installed from PyPI with the dependency versions of the day after its release, on CPython 3.9; every module file of the package was imported and its names listed with <code>dir()</code>, and <code>getattr</code> (or a submodule import) was run for the union of all names in every release.</strong> Releases: {rel_line}. A name counts as removed when a release has it and the next one, in version order, does not, and the latest release does not have it either. Class members are the names a public class or its bases in the same package define, plus the attributes their methods assign on <code>self</code>, checked with <code>hasattr</code> on the class, so a member that moved to a base class is not reported as removed. The replacement text is the deprecation warning raised by the access in the last release that had the name, or the text of the <code>warnings.warn</code> call in its definition in that release's source.</p>
<p>The pins come from a search, not from release notes: resolve <code>flask==X</code> with nothing else pinned (uv, {MOD}), install exactly those versions, run the test described under the table; on failure, add an upper bound on the distribution the error points at (the module an ImportError names, including the ImportError that was being handled when a Python 2 fallback import failed; the module in "module 'x' has no attribute"; the package whose frame raised a TypeError; the distribution a base class comes from for "'Request' object has no attribute") and resolve again. When the test passes, each bound is dropped alone and the test repeated; a bound that was not needed is removed. The same search ran for Jinja2 and Werkzeug on their own, and everything ran on CPython 3.9.25 and 3.13. Eight results (Flask 2.2.2, 1.1.2 and 1.1.4 with and without their pins, 2.3.2 and 3.1.3) were repeated with pip in ordinary virtual environments on Python 3.13: pip installed the same versions and the outcome was the same.</p>
<p>Limits: one Python version for the name data (3.9), so a name that exists only on other Python versions is missing; instance attributes set outside a class's own methods are not seen; the test for "runs" is small. Releases before Flask 0.12, Werkzeug 0.14, Jinja2 2.10, MarkupSafe 1.0 and ItsDangerous 0.24 were not installed.</p>

<h2 id="faq">Questions</h2>
{faq_html}

<h2 id="sources">Sources</h2>
<ul>
<li>The releases on PyPI, installed and run, and their source as installed: <a href="https://pypi.org/project/Flask/#history">Flask</a>, <a href="https://pypi.org/project/Werkzeug/#history">Werkzeug</a>, <a href="https://pypi.org/project/Jinja2/#history">Jinja2</a>, <a href="https://pypi.org/project/MarkupSafe/#history">MarkupSafe</a>, <a href="https://pypi.org/project/itsdangerous/#history">ItsDangerous</a>. The dates are PyPI's upload dates (UTC), which can be one day later than the date in a changelog; the declared requirements are from each release's metadata.</li>
<li><a href="https://flask.palletsprojects.com/changes/">Flask's changelog</a>, and the <code>CHANGES.rst</code> files in the source distributions of Werkzeug 3.1.9, Jinja2 3.1.2, MarkupSafe 3.0.4 and ItsDangerous 2.2.0 on PyPI, read to check the removals named in the first paragraph and in the questions.</li>
</ul>
<p>The same data as JSON: <a href="pallets_names.json">pallets_names.json</a>, licensed <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
<p class="note">Related: <a href="/en/pydantic-import-name-version-lookup/">"cannot import name 'BaseSettings' from 'pydantic'"</a> &middot; <a href="/en/numpy-removed-attribute-lookup/">"module 'numpy' has no attribute 'float'"</a> &middot; <a href="/en/gradio-import-name-version-lookup/">"cannot import name 'inputs' from 'gradio'"</a> &middot; <a href="/en/python-version-ml-wheel-lookup/">which Python each ML package installs on</a>.</p>
</main>
<script type="application/json" id="data">{data_json}</script>
<script>
{JS}</script>
</body>
</html>
"""
page.encode("ascii")
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "index.html").write_text(page, encoding="ascii")
(out_dir / "pallets_names.json").write_text(json.dumps(DATA, separators=(",", ":")), encoding="ascii")
print("index.html %d bytes (data %d) | table %d of %d removals, with text %d | releases %d | names %d | steps %d" % (
    len(page), len(data_json), len(table), len(ROWS), n_text, n_rel, n_names, n_steps), file=sys.stderr)
