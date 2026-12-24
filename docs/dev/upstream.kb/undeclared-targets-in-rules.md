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

[bxl-deps]: ../../../poc/bxl-deps/README.md
