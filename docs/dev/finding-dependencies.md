# Finding dependencies during a build

Two different things are both called "the dependencies":

- **The bound**: everything a target might depend on. Queries need it without
  building anything, to work out what a change affects. It may be too large, but
  must not miss anything.
- **The finds**: what the target really uses. buck2 needs these to rebuild the right
  things, and only learns them during the build.

A design that has both keeps queries sound and rebuilds small. buck2's own
`dynamic_actions` and dep files work this way: candidates are declared, and the
build uses some of them. So the thing to improve is the cost of declaring the bound.

| | The bound | What it costs |
|---|---|---|
| [dynamic-deps][dynamic-deps] | a list of targets | every candidate is listed, for every page |
| [implied-targets][implied-targets] | a glob, and a list of other packages | queries see packages, not pages; packages may not form a cycle |
| [redo-scripts][redo-scripts] | a glob, and a list of other packages | as implied-targets; scripts must be safe to rerun; adding a file reruns the package's scripts |
| [found-deps][found-deps] | patterns, such as `//ship/...` | a patched buck2 |
| [bxl-deps][bxl-deps] | none, and no target to query | no target can use the result |
| [blocking-deps][blocking-deps] | none | queries miss the dependencies |

## Not tried

- **A lock file.** The finds are written to a checked-in file that `BUCK` loads, and
  a missing one fails the build and names the command to update it. Queries would be
  exact, but it writes to the source tree, which is [a minus][preferences].

[dynamic-deps]: ../../poc/dynamic-deps/README.md
[implied-targets]: ../../poc/implied-targets/README.md
[redo-scripts]: ../../poc/redo-scripts/README.md
[found-deps]: ../../poc/found-deps/README.md
[bxl-deps]: ../../poc/bxl-deps/README.md
[blocking-deps]: ../../poc/blocking-deps/README.md
[preferences]: preferences.md
