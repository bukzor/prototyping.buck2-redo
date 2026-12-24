---
status: drafted
---

# Let a rule look up targets it finds while building

Ordinary targets could then depend on what [bxl-deps][bxl-deps] can already build.
[found-deps][found-deps] is a working prototype: a new `dynattrs.dep()`, bounded by
the target's `within_view`. It is the only candidate that gives ordinary targets
real discovery and fits remote execution.

The next step is a question, not code: [the draft][question]. It meets the objection
in `../upstream.md` head on. The bound is the answer to it: the maintainers'
[change detector][btd] already treats patterns in `ci_deps` as dependencies. The
prototype's author put its chances at 1 in 10.

Giving rules BXL's own context instead was rejected: it is built from a BXL key,
and would expose far more.

[bxl-deps]: ../../../poc/bxl-deps/README.md
[found-deps]: ../../../poc/found-deps/README.md
[question]: ../../../poc/found-deps/question.md
[btd]: https://github.com/facebookincubator/buck2-change-detector
