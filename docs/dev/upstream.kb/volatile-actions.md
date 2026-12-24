---
status: prototyping
---

# `volatile = True` on `ctx.actions.run`

The action reruns on every command, like `redo-always`. If its output is
unchanged, nothing after it should rerun.

It would replace the clock that the wrappers of [external-deps][external-deps] and
## Paused 2026-12-24

The code is on branch `wip-volatile-actions` in `trash/buck2-volatile`, on bukzor's machine
only. Nobody has reviewed it, and its author stopped before reporting results.
It has the flag, a new `volatile.rs`, and buck2-style tests. The ports of
`external-deps` and `blocking-deps` are in `trash/volatile-pocs/`, and the test
harness in `trash/volatile-e2e/`. Left: finish measuring its cost, say how it fits
remote execution and whether it applies to upstream `main`, draft the comment for
#573.

[blocking-deps][blocking-deps] pass in, and the action in [host-facts][host-facts]
that rewrites its own input. It does not find dependencies.

This is the one code change with encouragement: on [#573][573] a commenter
proposes this API and calls the mood "basically positive. Just needs someone to go
and write some code".

The hard part is stopping at unchanged output. DICE, buck2's incremental engine,
has a "transient" flag for results that must not be reused, but it seems to spread
to whatever depends on them (`dice/dice/src/deps/graph.rs`; read, not tested).

It can run remotely, but would then observe the worker, not this machine. Facts
about the host also need `local_only = True`. Actions after it can be remote and
cached as usual.

[external-deps]: ../../../poc/external-deps/README.md
[blocking-deps]: ../../../poc/blocking-deps/README.md
[host-facts]: ../../../poc/host-facts/README.md
[573]: https://github.com/meta/buck2/issues/573
