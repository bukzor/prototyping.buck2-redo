---
status: prototyping
---

# Let a rule look up targets it finds while building

A rule could then do what [bxl-deps][bxl-deps] does, and ordinary targets could
depend on the result. That is the one thing BXL lacks for redo-style builds.

A rule can already call `bxl.dynamic_actions`, but its function is given `actions`
where a BXL script's is given `bxl_ctx`. `execute_lambda` in
`app/buck2_dynamic_actions/src/deferred.rs` chooses. The other route is a new kind
of `dynattrs` attribute that reads labels from a built file.

This is the objection in `../upstream.md` exactly. Ask before offering code,
perhaps with an allowlist that is empty by default.

## Paused 2026-12-24

The code is on branch `wip-undeclared-targets-in-rules` in `trash/buck2-bxl-rules`, on bukzor's machine
only. Nobody has reviewed it, and its author stopped before reporting results.
It adds a new kind of `dynattrs`, not a BXL context. The guide story as an ordinary
target, with tests, is in `trash/bxl-rules-demo/`. Left: finish the tests, answer
what happens with cycles, deleted targets, visibility and platforms, and draft the
question for the maintainers.

[bxl-deps]: ../../../poc/bxl-deps/README.md
