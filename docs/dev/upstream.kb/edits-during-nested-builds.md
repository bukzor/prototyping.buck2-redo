---
status: declined
---

# Let nested builds survive an edit

Saving any file while an action runs `buck2 build` makes buck2 refuse the nested
build. It could reuse the outer build's view of the files instead.
[patched-buck2][patched-buck2] has a small patch, and what it still gets wrong.

Not worth proposing now: [redo-scripts][redo-scripts] needs no nested builds.

This hides no new dependencies. The likely answer is that the [docs][faq] already
tell nested builds to use `--isolation-dir`, which gives up the shared daemon that
[blocking-deps][blocking-deps] relies on.

[redo-scripts]: ../../../poc/redo-scripts/README.md
[patched-buck2]: ../../../poc/patched-buck2/README.md
[faq]: https://buck2.build/docs/users/faq/common_issues/
[blocking-deps]: ../../../poc/blocking-deps/README.md
