"""usage: python -I probe.py <sys.path entries joined by ':'> <package> dir > dir.json
          python -I probe.py <sys.path entries joined by ':'> <package> get names.json > get.json
dir: every module file of the installed package (found on disk, so a module that fails to import is still listed), imported; for each, its public
     names (plus the few underscore names people import, KEEP) with a kind: m submodule of the package, c class, f callable, o other,
     x a module or object that comes from outside the six distributions (os, typing, json ...). The letter is upper case when the module's own
     source binds the name at top level with def, class or assignment (so lower case = the module only imported it).
     For each public class defined in the package, under "<package>:<class name>": the public members defined by it or by its bases in the same
     package, and the attributes their methods assign on self (classes of the same name in different modules are merged).
get: for the union of names over all releases: import the module and getattr the name, recording o (there), w<text> (there, with the first
     deprecation warning the access raised) or g (not there); a name that is not an attribute is also tried as a submodule import.
     For a class key: o if hasattr(class, name) for a class of that name (so a member that moved to a base class, in this or another
     distribution, is still there), or a method of the class or its bases assigns self.<name>; d (cannot tell) if it is not found but the
     class or a base defines __getattr__."""
import importlib, inspect, json, os, sys, types, warnings
ROOTS = sys.argv[1].split(os.pathsep)
sys.path[:0] = ROOTS
PKG, MODE = sys.argv[2], sys.argv[3]
warnings.simplefilter("ignore")
SIX = {"flask", "werkzeug", "jinja2", "markupsafe", "itsdangerous", "click"}
KEEP = {"_request_ctx_stack", "_app_ctx_stack", "_cv_app", "_cv_request", "__version__"}


def imp(name):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return importlib.import_module(name), None
        except BaseException as e:
            return None, "%s: %s" % (type(e).__name__, str(e).split(" (/")[0][:200])


top, err = imp(PKG)
if top is None:
    print(json.dumps({"fatal": err}))
    sys.exit(0)
try:
    try:
        from importlib.metadata import version
    except ImportError:
        from importlib_metadata import version
    ver = version(PKG)
except Exception:
    ver = getattr(top, "__version__", None)


_src = {}
def self_assigned(b):
    """Names a class's methods assign on self (instance attributes), from its source."""
    import ast, textwrap
    if b not in _src:
        got = set()
        try:
            t = ast.parse(textwrap.dedent(inspect.getsource(b)))
            for x in ast.walk(t):
                if isinstance(x, ast.Attribute) and isinstance(x.ctx, ast.Store) and isinstance(x.value, ast.Name) and x.value.id == "self" and not x.attr.startswith("_"):
                    got.add(x.attr)
        except Exception:
            pass
        _src[b] = got
    return _src[b]


def own_members(c):
    mem = set()
    for b in c.__mro__:
        if b.__module__.split(".")[0] == PKG:
            mem.update(k for k in vars(b) if not k.startswith("_"))
            mem.update(self_assigned(b))
    return mem


def has_member(c, n):
    return hasattr(c, n) or any(n in self_assigned(b) for b in c.__mro__ if b.__module__.split(".")[0] in SIX)


def scan():
    base = os.path.dirname(top.__file__)
    mods = [PKG]
    for d, ds, fs in os.walk(base) if hasattr(top, "__path__") else []:   # itsdangerous 0.24 is a single file
        ds[:] = [x for x in ds if x not in ("__pycache__", "tests", "testsuite")]
        for f in sorted(fs):
            if f.endswith(".py") and f != "__main__.py":
                rel = os.path.relpath(os.path.join(d, f), base)[:-3].replace(os.sep, ".")
                rel = rel[:-len(".__init__")] if rel.endswith(".__init__") else ("" if rel == "__init__" else rel)
                mods.append(PKG + ("." + rel if rel else ""))
    out, classes, loaded = {}, {}, {}
    global cobjs
    cobjs = {}
    for m in sorted(set(mods)):
        mod, err = imp(m)
        names, here = {}, set()
        if mod is not None:
            loaded[m] = mod
            try:   # names the module's own source binds at top level with def, class or assignment (not with import)
                import ast
                for st in ast.parse(open(mod.__file__, encoding="utf-8").read()).body:
                    if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        here.add(st.name)
                    for tg in (st.targets if isinstance(st, ast.Assign) else [st.target] if isinstance(st, ast.AnnAssign) else []):
                        here.update(x.id for x in ast.walk(tg) if isinstance(x, ast.Name))
                    if isinstance(st, ast.ImportFrom) and st.level == 1 and st.module and os.path.basename(mod.__file__) == "__init__.py":
                        here.update(a.asname or a.name for a in st.names)   # a package re-exporting from its own submodule
            except Exception:
                pass
            for n in dir(mod):
                if n.startswith("_") and n not in KEEP:
                    continue
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        v = getattr(mod, n)
                except BaseException:
                    continue
                origin = getattr(v, "__module__", None)
                if isinstance(v, types.ModuleType):
                    names[n] = "m" if v.__name__.split(".")[0] == PKG else "x"
                elif (isinstance(origin, str) and origin.split(".")[0] not in SIX) or type(v).__module__ == "typing":
                    names[n] = "x"
                elif inspect.isclass(v):
                    names[n] = "c"
                    if origin and origin.split(".")[0] == PKG and "." not in v.__qualname__ and "<" not in v.__qualname__:
                        classes.setdefault("%s:%s" % (PKG, v.__name__), set()).update(own_members(v))
                        cobjs.setdefault("%s:%s" % (PKG, v.__name__), []).append(v)
                else:
                    names[n] = "f" if callable(v) else "o"
        out[m] = {"err": err, "names": {n: (kd.upper() if n in here else kd) for n, kd in names.items()}}
    return out, classes, loaded


if MODE == "dir":
    out, classes, loaded = scan()
    print(json.dumps({"package": PKG, "version": ver, "python": sys.version.split()[0], "modules": out, "classes": {k: sorted(v) for k, v in classes.items()}}))
else:
    want = json.load(open(sys.argv[4]))
    res = {}
    # module names first, before anything else touches the modules: Werkzeug 0.15-0.16 warns only on the first access of a moved top-level name
    for k in sorted((k for k in want if ":" not in k), key=lambda k: (k != PKG, k)):
        obj, err = imp(k)
        if obj is None:
            res[k] = None
            continue
        r = {}
        for n in want[k]:
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                try:
                    getattr(obj, n)
                    ok = True
                except BaseException:
                    ok = False
                    if hasattr(obj, "__path__"):
                        try:
                            importlib.import_module(k + "." + n)
                            ok = True
                        except BaseException:
                            pass
                dep = [str(x.message) for x in w if issubclass(x.category, (DeprecationWarning, FutureWarning, PendingDeprecationWarning))]
                r[n] = ("w" + " ".join(dep[0].split()) if dep else "o") if ok else "g"
        res[k] = r
    out, classes, loaded = scan()
    for k in want:
        if ":" in k:
            if k not in classes:
                res[k] = None
                continue
            # a class that answers attribute access in __getattr__ (Werkzeug 2.3+ Authorization, LocalProxy ...): absence cannot be told from the class
            dyn = any("__getattr__" in vars(b) for c in cobjs[k] for b in c.__mro__ if b is not object)
            res[k] = {n: ("o" if any(has_member(c, n) for c in cobjs[k]) else "d" if dyn else "g") for n in want[k]}
        elif res[k] is None and k in out:   # the file is there but the import failed in this environment
            res[k] = {"!": out[k]["err"]}
        elif res[k] is not None and k not in out:
            res[k] = None
    print(json.dumps({"package": PKG, "version": ver, "get": res}))
