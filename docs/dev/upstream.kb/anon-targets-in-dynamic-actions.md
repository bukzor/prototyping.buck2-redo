---
status: idea
---

# Let dynamic actions use anonymous targets

An anonymous target is made by a rule while it runs, and is built once however many
rules ask for the same one. A dynamic action may not make them: `assert_no_promises`
in `app/buck2_dynamic_actions/src/deferred.rs` refuses.

With them, [redo-scripts][redo-scripts] could support `default.do`: a request for
`foo.o` would create the target that builds it. Until then, such outputs would have to
be listed in a `BUCK` file, perhaps by a glob.

Not checked: why it is refused, how large a change would be, and what the maintainers
think. Read the history of that check first.

[redo-scripts]: ../../../poc/redo-scripts/README.md
