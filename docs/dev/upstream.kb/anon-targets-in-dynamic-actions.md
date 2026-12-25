---
status: prototyping
---

# Let dynamic actions use anonymous targets

An anonymous target is made by a rule while it runs, and is built once however many
rules ask for the same one. A dynamic action may not make them: `assert_no_promises`
in `app/buck2_dynamic_actions/src/deferred.rs` refuses.

**[A prototype][found-outputs] works.** It runs `default.do` scripts for ordinary targets, with one
build of `foo.o` shared across packages. All that was missing was a place to wait after the
function returns, as rules have. It is two commits, of about 90 and 40 changed lines:

1. Evaluate dynamic actions the way rules are. No change in behavior.
2. Let them create anonymous targets.

**For it:**

- Queries lose nothing: the new target can use only what the dynamic action was given.
- The refusal is in buck2's first public commit, with no reason. BXL's dynamic actions
  already allow it.
- Others want it. On [#290][290], generating Rust targets from Cargo files, a user asked
  in 2024 whether there is a special reason for the refusal. Nobody answered. The author of
  both features had written there that he saw no "fundamental reason not to do it this way".

**Against it:**

- On [#615][615], a maintainer would "prefer that you didn't" share work through anonymous
  targets, and would make such patterns unnecessary by merging identical actions instead.
  That was about one program built in many configurations.
- Every dynamic action would run in a different evaluator, and be cancelled differently.
- `buck2 debug anon-targets` would miss the new ones.

**Before sending:** run upstream's own tests, compare speed and memory with stock, and
ask on #290 first.

[found-outputs]: ../../../poc/found-outputs/README.md
[290]: https://github.com/meta/buck2/issues/290
[615]: https://github.com/meta/buck2/issues/615
