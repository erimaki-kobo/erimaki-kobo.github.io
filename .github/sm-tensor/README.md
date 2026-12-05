# llama-cpp-split-mode-tensor-support-lookup

Source of https://erimaki-kobo.github.io/en/llama-cpp-split-mode-tensor-support-lookup/ : which llama.cpp
builds accept `--split-mode tensor` for each architecture (the deny list in `llm_arch_supports_sm_tensor()`),
the build range of every `-sm tensor` startup message, and the builds in which the architecture check
cannot fire. Read from git history; nothing is compiled or run.

Rebuild: `bash .github/sm-tensor/run.sh /tmp/smt-work 2026-11-30 <today>`, then copy `page/index.html` and
`page/data.json` to `en/llama-cpp-split-mode-tensor-support-lookup/`. About 3 minutes (clone 20 s, extract.py
70 s, the rest seconds). `hist.json` here is the output of extract.py for b8738..b12860, extended to b12997 by
extend.py (below), so `python3 build_page.py hist.json out/` rebuilds the page without a clone.

Extending to a newer tag without `git log -S` or `git grep` (2026-12-05, b12860 -> b12997):
`git clone --bare --filter=blob:none https://github.com/ggml-org/llama.cpp llama.cpp.git` (a few seconds), then
`python3 extend.py llama.cpp.git hist.json b12997 hist_new.json` (about 20 s) and build_page.py on hist_new.json.
extend.py reads `git show refs/tags/bN:<file>` for named files only: src/llama-arch.cpp at the new tags where it
changed (parsed as in extract.py), src/llama-model.cpp and src/llama.cpp where they changed (guard form), the files
that held each tracked message (it stops if a message leaves all of them), and the facts and docs/multi-gpu.md at
the new tag. Result for b12997: 100 new first-parent tags; apertus refused from b12898 (#32880); clef-omni (b12920,
#33354) and ergo (b12938, #33485) added as accepted; 185 names, 46 refused, the same list as
`git show b12997:src/llama-arch.cpp | sm_tensor_list.py` (an independent regex reader). docs/multi-gpu.md did not
change: its list still has 22 names, 25 refused ones are missing. validate.py's architecture part (git show only):
190 sampled tags, 35,150 checks, mismatches 0; its message part (git grep) was not run for this extension.
test_page.js: 0 failures (2 apertus checks added); check_browser.js: 0 failures.

| step | file | what |
| --- | --- | --- |
| 1 | extract.py | walks the first-parent history from d6f3030047 (PR #19378, b8738) to the newest `b####` tag: parses the architecture names and the deny list in every version of `src/llama-arch.cpp`, classifies the guard around the "not implemented for architecture" throw (reachable via the device list / unreachable / via the load parameter), and finds the first and last tag containing each tracked message. Asserts the facts the page states about the newest tag (defaults, fallbacks, that the `--fit` message is a warning) |
| 2 | build_page.py | `index.html` and `data.json`. Every build named in the prose is guarded by an assert, so a changed history stops the build until the text is re-read. Also compares the deny list with the list printed in `docs/multi-gpu.md` |
| 3 | validate.py | independent reader: for 182 sampled tags (every tag where something changes, the tag before it, and every 60th) checks each architecture against the tag's source, and greps each message at the edges of its range. Must print `mismatches: 0` |
| 4 | test_page.js | runs the page's script with a stub DOM: the lookup must agree with the 33,306 (tag, architecture) pairs from step 3, known inputs give known answers, every architecture x build renders |
| 5 | check_browser.js | Chromium at 375 px and 1280 px: no horizontal overflow, no console errors, lookup and filter work |

When to rebuild: a new architecture, or a change to `llm_arch_supports_sm_tensor()`, the guard in
`llama_model_create()`, or the messages. build_page.py will stop on its asserts (range, counts, the worked
examples); update the prose and the expected values together.

Not derived by the scripts (checked by hand on 2026-11-30, keep in sync when editing):
- the issue table: what each thread reports (#22817, #22307, #22197, #24309) was read from the issue pages;
  the builds of the named fixes come from `git log --first-parent --grep='(#N)'` and `git tag --contains`
  (#23843 -> b9434, #29266 -> b11125, #25276 -> b9877, #22362 -> b8940; commit 8bc492e -> first tag b8914).
- the "cause and fix" column of the message table is our reading of the code around each message.
