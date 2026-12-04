"""usage: python -I smoke.py <sys.path entries joined by ':'> flask|flask-serve|jinja2|werkzeug
Imports the package and does one small real thing with it. Prints one JSON object:
{"ok": true} or {"ok": false, "stage": "import"|"request"|"test client"|"run", "type": ..., "msg": ..., "context_msg": the error that was being handled, if any,
 "blame": the distribution to lower, "frames": [[top-level package, file, line], ...]}.
flask: an app with a secret key, a route that sets the session and renders a template with autoescape and url_for, a route that returns jsonify.
       Stage "request": both routes called as a WSGI application with a hand-made environ (no werkzeug.test), the session cookie carried over.
       Stage "test client": the same two requests with app.test_client(). flask-serve stops before the test client.  jinja2: render a template with a filter and autoescape.  werkzeug: a Response served through the test client,
       a URL map match, and a password hash round trip."""
import json, os, re, sys, traceback, warnings
ROOTS = sys.argv[1].split(os.pathsep)
sys.path[:0] = ROOTS
warnings.simplefilter("ignore")
what = sys.argv[2]
stage = "import"


def t_flask(client=True):
    global stage
    import io
    import flask
    stage = "request"
    app = flask.Flask("smoke")
    app.secret_key = "k"
    app.config["TESTING"] = True   # exceptions propagate instead of becoming a 500

    @app.route("/")
    def index():
        flask.session["a"] = 1
        return flask.render_template_string("<p>{{ x }} {{ url_for('index') }}</p>", x="<b>")

    @app.route("/j")
    def j():
        return flask.jsonify(a=flask.session.get("a"), q=flask.request.args.get("q"))

    def wsgi(path, query="", cookie=None):
        env = {"REQUEST_METHOD": "GET", "SCRIPT_NAME": "", "PATH_INFO": path, "QUERY_STRING": query, "SERVER_NAME": "localhost", "SERVER_PORT": "80",
               "HTTP_HOST": "localhost", "SERVER_PROTOCOL": "HTTP/1.1", "wsgi.version": (1, 0), "wsgi.url_scheme": "http", "wsgi.input": io.BytesIO(b""),
               "wsgi.errors": sys.stderr, "wsgi.multithread": False, "wsgi.multiprocess": False, "wsgi.run_once": False}
        if cookie:
            env["HTTP_COOKIE"] = cookie
        got = {}
        it = app(env, lambda status, headers, exc_info=None: got.update(status=status, headers=headers))
        body = b"".join(it)
        getattr(it, "close", lambda: None)()
        return got["status"], dict(got["headers"]), body
    st, hd, body = wsgi("/")
    assert st.startswith("200") and b"&lt;b&gt; /" in body, (st, body)
    st, hd, body = wsgi("/j", "q=1", hd["Set-Cookie"].split(";")[0])
    assert st.startswith("200") and json.loads(body.decode()) == {"a": 1, "q": "1"}, (st, body)
    if not client:
        return
    stage = "test client"
    c = app.test_client()
    r = c.get("/")
    assert r.status_code == 200 and b"&lt;b&gt; /" in r.data, (r.status_code, r.data)
    r = c.get("/j?q=1")
    assert r.status_code == 200 and json.loads(r.data.decode()) == {"a": 1, "q": "1"}, (r.status_code, r.data)


def t_jinja2():
    global stage
    import jinja2
    stage = "run"
    assert jinja2.Template("{{ x|upper }}-{{ y|e }}").render(x="a", y="<") == "A-&lt;"
    env = jinja2.Environment(autoescape=True, loader=jinja2.DictLoader({"t": "{{ x }}"}))
    assert env.get_template("t").render(x="<b>") == "&lt;b&gt;"


def t_werkzeug():
    global stage
    import werkzeug
    from werkzeug.wrappers import Request, Response
    from werkzeug.test import Client
    from werkzeug.routing import Map, Rule
    from werkzeug.security import generate_password_hash, check_password_hash
    stage = "run"

    @Request.application
    def app(request):
        return Response("q=%s" % request.args.get("q"))
    r = Client(app, Response).get("/?q=1")
    assert r.status_code == 200 and r.data == b"q=1", (r.status_code, r.data)
    assert Map([Rule("/u/<int:i>", endpoint="u")]).bind("localhost").match("/u/3") == ("u", {"i": 3})
    assert check_password_hash(generate_password_hash("x"), "x")


DISTS = ["flask", "werkzeug", "jinja2", "markupsafe", "itsdangerous", "click"]
ROOT = what.split("-")[0]


def strip(e):
    msg = re.sub(r" \((/|unknown location)[^)]*\)", "", str(e))
    for r in ROOTS:
        msg = msg.replace(r + os.sep, "")
    return msg[:400]


try:
    {"flask": t_flask, "flask-serve": lambda: t_flask(False), "jinja2": t_jinja2, "werkzeug": t_werkzeug}[what]()
    print(json.dumps({"ok": True}))
except BaseException as e:
    frames = []
    for f in traceback.extract_tb(e.__traceback__):
        fn = f.filename
        for r in ROOTS:
            if fn.startswith(r + os.sep):
                rel = fn[len(r) + 1:]
                frames.append([rel.split(os.sep)[0].replace(".py", ""), rel, f.lineno])
    # which distribution to lower: (a) the first ImportError in the chain (the error, then the errors being handled when it was raised) that
    # names a module of another of the six; (b) "module 'X' has no attribute"; (c) the package of the innermost frame;
    # (d) "'C' object has no attribute": the distribution a base class of C comes from
    blame, chain, x = None, [], e
    while x is not None and len(chain) < 5:
        chain.append(x)
        x = x.__context__
    for x in chain:
        top = (getattr(x, "name", None) or "").split(".")[0] if isinstance(x, ImportError) else ""
        if top in DISTS and top != ROOT:
            blame = top
            break
    if not blame:
        m = re.match(r"module '(\w+)[\w.]*' has no attribute", str(e))
        if isinstance(e, AttributeError) and m and m.group(1) in DISTS and m.group(1) != ROOT:
            blame = m.group(1)
        elif not isinstance(e, ImportError) and frames and frames[-1][0] in DISTS and frames[-1][0] != ROOT:
            blame = frames[-1][0]
        m = re.match(r"'(\w+)' object has no attribute", str(e))
        if not blame and isinstance(e, AttributeError) and m:   # (d) a class of that name whose bases come from another of the six
            for mod in list(sys.modules.values()):
                c = getattr(mod, m.group(1), None) if getattr(mod, "__name__", "").split(".")[0] in DISTS else None
                tops = [b.__module__.split(".")[0] for b in getattr(c, "__mro__", ())]
                tops = [t for t in tops if t in DISTS and t != ROOT]
                if tops:
                    blame = tops[0]
                    break
    print(json.dumps({"ok": False, "stage": stage, "type": type(e).__name__, "msg": strip(e),
                      "context_msg": strip(chain[1]) if len(chain) > 1 else None, "blame": blame, "frames": frames[-3:]}))
