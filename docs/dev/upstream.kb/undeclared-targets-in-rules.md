---
status: drafted
---

# Let a rule look up targets it finds while building

Ordinary targets could then depend on what [bxl-deps][bxl-deps] can already build.
[found-deps][found-deps] is a working prototype: a new `dynattrs.dep()`, bounded by
the target's `within_view`. It fits remote execution.

**Do not send it as it is.** Speed does not justify it: a declared list of 10,000
candidates [costs almost nothing][finding]. We found nobody who needs more than such a
list. And [lazy dependencies][lazy] would fix the list's other faults without
hiding anything from queries. If anything is asked upstream, ask about those, not [the
question drafted here][question].

Giving rules BXL's own context instead was rejected: it is built from a BXL key,
and would expose far more.

[bxl-deps]: ../../../poc/bxl-deps/README.md
[found-deps]: ../../../poc/found-deps/README.md
[question]: ../../../poc/found-deps/question.md
[finding]: ../finding-dependencies.md
[lazy]: lazy-dependencies.md
