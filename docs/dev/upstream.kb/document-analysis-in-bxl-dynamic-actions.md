---
status: sent
draft: https://github.com/bukzor/buck2/pull/1
---

# Document that `analysis()` works in BXL dynamic actions

The how-to page says `build()` is unavailable there, which reads as if BXL cannot
build targets that it learns about from a file. It can: [bxl-deps][bxl-deps] does.
The change adds a short example.

bukzor approved it, and it was sent as [#1713][1713] on 2026-12-25. It cannot be merged
until bukzor signs Meta's contributor agreement.

The feature is deliberate. [573000b7b][commit] says a user asked for
`configured_targets()` and `analysis()` there.

The example was run as printed. The docs website was not built, so the new link
within the page is unchecked.

[1713]: https://github.com/meta/buck2/pull/1713
[bxl-deps]: ../../../poc/bxl-deps/README.md
[commit]: https://github.com/meta/buck2/commit/573000b7b
