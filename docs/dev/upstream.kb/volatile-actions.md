---
status: sent
draft: https://github.com/bukzor/buck2/pull/4
---

# `volatile = True` on `ctx.actions.run`

The action reruns on every command. If its output is unchanged, nothing after it
reruns.

For us it is the missing `redo-always` of [redo-scripts][redo-scripts]: a volatile
action writes the time to a file, and `redo-always` asks for that file. Tried by hand
with the patched buck2, and it worked. It also replaces the clock that the wrappers of
[external-deps][external-deps] and [blocking-deps][blocking-deps] pass in, and the
action in [host-facts][host-facts] that rewrites its own input. It does not find
dependencies.

This is the one code change with encouragement: on [#573][573] Jakob
Degen, a core developer, proposes this API and calls the mood "basically positive. Just needs someone to go
and write some code". bukzor approved a [comment][comment] there, posted on
2026-12-25, to agree on the design before offering code. No pull request is open
upstream; the comment links to the draft.

How it works, and why:

- Volatile actions depend on a counter that a new command raises, if one of them ran
  since. DICE's own "transient" flag would rerun everything after them too.
- Commands that overlap share the counter, and so one run. Otherwise buck2 refuses a
  nested build as "a different state". So a command that starts during a long build
  can see an older value, which is the likeliest objection.
- It can run remotely, but would then observe the worker, not this machine. Facts
  about the host also need `local_only = True`. Actions after it can be remote and
  cached as usual.

Not checked: a remote backend, and buck2's full test suite.

[redo-scripts]: ../../../poc/redo-scripts/README.md
[external-deps]: ../../../poc/external-deps/README.md
[blocking-deps]: ../../../poc/blocking-deps/README.md
[host-facts]: ../../../poc/host-facts/README.md
[573]: https://github.com/meta/buck2/issues/573
[comment]: https://github.com/meta/buck2/issues/573#issuecomment-8059641603
