"""List every option string `vllm serve` accepts in the installed vLLM, with its argparse action class.
Builds the real serve parser on CPU (no GPU, no model). Used for vllm_cli_paired.json.
usage: python vllm_serve_opts.py opts.json [modules to stub, e.g. uvicorn,watchfiles,orjson]
The optional stubs stand in for server-only packages that a partial install lacks; the parser does not use them.
Then: the EnableDisableAction names that are not in out/data.json for that release, minus the --no-X forms."""
import json, sys, argparse, types, importlib.abc, importlib.machinery
STUB = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else set()
class _Any(types.ModuleType):
    def __getattr__(self, k):
        if k.startswith("__"): raise AttributeError(k)
        return type(k, (), {"__init__": lambda *a, **kw: None, "__call__": lambda *a, **kw: None})
class _F(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in STUB: return importlib.machinery.ModuleSpec(name, self, is_package=True)
    def create_module(self, spec): m = _Any(spec.name); m.__path__ = []; return m
    def exec_module(self, m): pass
sys.meta_path.insert(0, _F())
import vllm.platforms as P
from vllm.platforms.cpu import CpuPlatform
P._current_platform = CpuPlatform()
from vllm.utils.argparse_utils import FlexibleArgumentParser
from vllm.entrypoints.cli.serve import ServeSubcommand
root = FlexibleArgumentParser(prog="vllm")
subs = root.add_subparsers(dest="subparser")
sp = ServeSubcommand().subparser_init(subs)
out = {}
def walk(p):
    for a in p._actions:
        for o in a.option_strings:
            out[o] = type(a).__name__
walk(sp)
json.dump(out, open(sys.argv[1], "w"), indent=0, sort_keys=True)
print(len(out), "option strings;", sum(1 for v in out.values() if v == "EnableDisableAction"), "from EnableDisableAction")
