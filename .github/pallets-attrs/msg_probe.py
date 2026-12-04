"""usage: python -I msg_probe.py <sys.path entries joined by ':'> <package> want.json > msgs.json
want.json: {module or "<package>:<Class>": [names]} that this release has and the next one does not. For each name, the deprecation text in this
release's installed source:
1. the strings of warnings.warn calls (with a deprecation category, or the words deprecat / will be removed / renamed / no longer) and decorators in the definition of the name: the def or class the object comes from,
   or, for a class member, the method of that name in a class of that name; module-level string constants and f-strings are resolved as far as possible;
2. otherwise the shortest string in the package that starts with the name in quotes ('name', '<this module>.name', '<this class>.name') or with
   "name is deprecated", and goes on to say deprecated / will be removed / renamed (marked [found by text search])."""
import ast, importlib, inspect, json, os, re, sys, warnings
ROOTS = sys.argv[1].split(os.pathsep)
sys.path[:0] = ROOTS
PKG = sys.argv[2]
warnings.simplefilter("ignore")
top = importlib.import_module(PKG)
BASE = os.path.dirname(top.__file__) if hasattr(top, "__path__") else None
FILES = []
if BASE:
    for d, ds, fs in os.walk(BASE):
        ds[:] = [x for x in ds if x not in ("__pycache__", "tests", "testsuite")]
        FILES += [os.path.join(d, f) for f in fs if f.endswith(".py")]
else:
    FILES = [top.__file__]


def text(node, consts):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id in consts:
        return consts[node.id]
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{...}" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        a = text(node.left, consts)
        if isinstance(node.op, ast.Mod):
            return a
        b = text(node.right, consts)
        return a + b if a is not None and b is not None else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return text(node.func.value, consts)
    return None


WORDS = re.compile(r"deprecat|will be removed|renamed|no longer", re.I)
def strings_of(call, consts):
    out = [text(a, consts) for a in call.args] + [text(k.value, consts) for k in call.keywords if k.arg in ("message", "msg")]
    cat = any(getattr(a, "id", getattr(a, "attr", "")) in ("DeprecationWarning", "FutureWarning", "PendingDeprecationWarning") for a in list(call.args) + [k.value for k in call.keywords])
    return [" ".join(s.split()) for s in out if s and (cat or WORDS.search(s))]


parsed = {}
def tree_of(path):
    if path not in parsed:
        t = ast.parse(open(path, encoding="utf-8").read())
        consts = {}
        for n in t.body:
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                s = text(n.value, consts)
                if s:
                    consts[n.targets[0].id] = s
        parsed[path] = (t, consts)
    return parsed[path]


def in_def(d, consts):
    msgs = []
    for dec in d.decorator_list:
        if isinstance(dec, ast.Call):
            msgs += strings_of(dec, consts)
    for c in ast.walk(d):
        if isinstance(c, ast.Call) and getattr(c.func, "attr", getattr(c.func, "id", "")) in ("warn", "deprecated", "_deprecated"):
            msgs += strings_of(c, consts)
    return msgs


out = {}
for k, names in json.load(open(sys.argv[3])).items():
    for n in names:
        msgs = []
        if ":" in k:
            cname = k.split(":")[1]
            for path in FILES:
                try:
                    t, consts = tree_of(path)
                except (SyntaxError, UnicodeDecodeError):
                    continue
                for cd in ast.walk(t):
                    if isinstance(cd, ast.ClassDef) and cd.name == cname:
                        for d in cd.body:
                            if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef)) and d.name == n:
                                msgs += in_def(d, consts)
        else:
            try:
                mod = importlib.import_module(k)
                a = inspect.getattr_static(mod, n)
                f = getattr(a, "__func__", a)
                path = inspect.getsourcefile(inspect.unwrap(f) if callable(f) else f)
            except BaseException:
                path = None
            if path and path.endswith(".py") and os.path.exists(path) and any(path.startswith(r + os.sep) for r in ROOTS):
                t, consts = tree_of(path)
                want = {n, getattr(f, "__name__", n)}
                for d in t.body:
                    if isinstance(d, (ast.FunctionDef, ast.ClassDef)) and d.name in want:
                        msgs += in_def(d, consts)
        if msgs:
            out.setdefault(k, {})[n] = msgs[0]
pool = []
for path in FILES:
    try:
        t, consts = tree_of(path)
    except (SyntaxError, UnicodeDecodeError):
        continue
    for c in ast.walk(t):
        if isinstance(c, (ast.Constant, ast.JoinedStr, ast.BinOp)):
            s = text(c, consts)
            if s and WORDS.search(s) and len(s) < 400 and "\n\n" not in s and ":param" not in s and ".. " not in s:
                pool.append(" ".join(s.split()))
STRICT = re.compile(r"deprecat|will be removed|renamed", re.I)
for k, names in json.load(open(sys.argv[3])).items():
    for n in names:
        if n in out.get(k, {}) or len(n) < 5:
            continue
        # the text starts with the name itself, quoted ('name', 'module.name', 'Class.name', 'app.name') or bare ("name is deprecated"),
        # and the qualifier, if any, is this module or this class
        rx = re.compile(r"^(?:The )?(?:(['\"`])(?:([\w.]+)\.)?%s\1|%s(?= is deprecated))(.*)$" % (re.escape(n), re.escape(n)))
        hits = []
        for t in pool:
            mm = rx.match(t)
            if not mm or not STRICT.search(mm.group(3)):
                continue
            q = mm.group(2)
            if ":" in k:
                ok = q is None or q == k.split(":")[1] or (q in ("app", "bp") and k.split(":")[1] in ("Flask", "Blueprint", "Scaffold"))
            else:
                ok = q is None or q == k
            if ok:
                hits.append(t)
        if hits:
            out.setdefault(k, {})[n] = min(hits, key=len) + " [found by text search]"
print(json.dumps(out, indent=0))
