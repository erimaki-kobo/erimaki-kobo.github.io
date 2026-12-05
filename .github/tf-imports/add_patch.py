#!/usr/bin/env python3
"""Add patch_check.py's findings to data.json as "patch": {"<kind>:<name>": [[version, date, has], ...]}.
usage: python3 -I add_patch.py data.json patch_check.json   (data.json is rewritten in place)
Each entry lists the patch releases where the name's presence differs from the first release of the same minor.
build_page.py and tool.js print them next to the per-minor ranges."""
import json, sys
D, C = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
D["patch"] = {"%s:%s" % (d["kind"], d["name"]): d["releases"] for d in C["diffs"]}
D["patch_read"] = C["releases_read"]
json.dump(D, open(sys.argv[1], "w"), separators=(",", ":"), sort_keys=True)
print("patch entries:", len(D["patch"]), file=sys.stderr)
