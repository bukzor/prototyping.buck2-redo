---
status: sent
draft: https://github.com/bukzor/buck2/pull/3
---

# Let dynamic actions use anonymous targets

An anonymous target is made by a rule while it runs, and is built once however many
rules ask for the same one. A dynamic action may not make them: `assert_no_promises`
in `app/buck2_dynamic_actions/src/deferred.rs` refuses.

**[A prototype][found-outputs] works.** It runs `default.do` scripts for ordinary targets, with one
build of `foo.o` shared across packages. All that was missing was a place to wait after the
function returns, as rules have. It is two commits, ported to
upstream's `main`:

1. Evaluate dynamic actions the way rules are. Same results, but cancelled as rules are.
2. Let them create anonymous targets.

**For it:**

- Queries lose nothing: the new target can use only what the dynamic action was given.
- The refusal is in buck2's first public commit, with no reason. BXL's dynamic actions
  already allow it.
- It broke nothing we could find: the unit tests of 7 crates and 867 end-to-end tests gave the
  same results with and without it, and so did speed and memory. The draft has the numbers.
- Others want it. On [#290][290], generating Rust targets from Cargo files, a user asked
  in 2024 whether there is a special reason for the refusal. Nobody answered. The author of
  both features had written there that he saw no "fundamental reason not to do it this way".

**Against it:**

- On [#615][615], Jakob Degen would "prefer that you didn't" share work through anonymous
  targets, and would make such patterns unnecessary by merging identical actions instead.
  That was about one program built in many configurations. He has the most commits in the
  code that this changes, so expect him to review it.
- Every dynamic action would run in a different evaluator, and be cancelled differently.
- It makes work that queries cannot see easier to do, though they still see all it can use.

**Sent:** bukzor approved a [question][question] on #290, posted on 2026-12-25. It links to the
draft. If nobody objects, or nobody answers in about two weeks, open the pull request. Not tested: remote execution, macOS, Windows, a
release build, or a real project.

[found-outputs]: ../../../poc/found-outputs/README.md
[290]: https://github.com/meta/buck2/issues/290
[question]: https://github.com/meta/buck2/issues/290#issuecomment-8060201202
[615]: https://github.com/meta/buck2/issues/615
