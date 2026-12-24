---
status: declined
---

# Let a finished action report extra dependencies

An action lists the targets it used in a file, and buck2 records them as its
dependencies. [patched-buck2][patched-buck2] shows that this works, and where it
does not.

Not worth proposing: buck2's queries would miss these dependencies, the
maintainers' own objection. Buck2's caches would also have to skip such actions,
because their keys cover only declared inputs.

[patched-buck2]: ../../../poc/patched-buck2/README.md
