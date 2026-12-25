---
status: idea
---

# Let a rule declare a dependency that is analysed only if picked

A dynamic action picks from declared dependencies, but buck2 analyses all of them. So
one broken candidate fails the target, and two targets cannot list each other. A lazy
dependency would be declared, and seen by `uquery`, but ignored until picked.

`attrs.plugin_dep()` is nearly this: buck2 lists it as a dependency without analysing it.
It lacks only a way to get the target's outputs. Declaring candidates with it, and looking
them up with [found-deps][found-deps]' `dynattrs.dep()`, worked in a trial.

This suits upstream better than found-deps, since every dependency is declared. It does not
make a build faster: see [the cost of a long list][finding]. `cquery` would not see
the dependency, as it does not see plugins. Estimated at 400 lines.

Nobody is known to need it, which is the main reason not to write it yet.

[found-deps]: ../../../poc/found-deps/README.md
[finding]: ../finding-dependencies.md
