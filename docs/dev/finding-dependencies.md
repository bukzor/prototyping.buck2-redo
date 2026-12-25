# Finding dependencies during a build

> [!DRAFT] 2026-12-24: agent-authored. "Measured" and "tested" mean run here, on
> buck2 `2026-12-15`, locally. Nothing has run against a remote backend.

buck2 fixes the targets, and what each may use, before it runs anything. redo decides
both as it goes. That is two problems, and buck2 stands differently on each:

- **Finding an input**: a built file says to include `//ship:deploy.txt`, which exists.
- **Finding an output**: a script asks for `foo.o`. Nobody declared it, but
  `default.o.do` can make it. `glob()` cannot help: it matches only source files that
  exist when `BUCK` files are read, and `foo.c` may itself be built.

## In short

| | Stock buck2 | A small patch | The limit |
|---|---|---|---|
| Finding an input | yes, from a declared list, which is cheap | declare it by pattern, or lazily | a target must say in advance what it might use |
| Finding an output | yes, but it cannot be shared between unrelated targets | shared by all who ask | what makes it may use only what the asker could |

**Someone who likes redo gets most of it**, and also queries, shared caches and remote
execution, which redo lacks. What they do not get is "ask for anything, anywhere,
undeclared". That is a policy of buck2's designers, not missing work.

## Why an input needs a bound, and an output does not

- **The bound** is everything a target might use. Queries need it without building
  anything, to work out what a change affects. It may be too large, but must not miss
  anything.
- **The finds** are what the target really uses, learned during the build.

Nobody can know what a built file will say without building it. So for inputs, pick two:

| Sound queries | No declared bound | Found by building | |
|---|---|---|---|
| yes | | yes | buck2, Bazel |
| | yes | yes | redo, Shake, Please, Nix's import from derivation |
| yes | yes | | Pants, which parses sources instead |

A new output adds nothing to the bound if its recipe reads only what the asker already
could. So for outputs, all three can be had. That is our reasoning, not a maintainer's.

buck2's designer drew the line in the same place: the action graph "Can be dynamic
(based on command results) but not reach out beyond the target graph"
([slides][slides], 2025).

## Finding an input

| | The bound | What it costs |
|---|---|---|
| [dynamic-deps][dynamic-deps] | a list of targets | every candidate is listed |
| [implied-targets][implied-targets] | a glob, and a list of other packages | queries see packages, not pages; packages may not form a cycle |
| [redo-scripts][redo-scripts] | a glob, and a list of other packages | as implied-targets; scripts must be safe to rerun; adding a file reruns the package's scripts |
| [found-deps][found-deps] | patterns, such as `//ship/...` | a patched buck2 |
| [bxl-deps][bxl-deps] | none, and no target to query | no target can use the result |
| [blocking-deps][blocking-deps] | none | queries miss the dependencies |

**A long list is cheap.** A declared dependency that a dynamic action does not pick is
analysed, but not built. Measured: 10,000 unused candidates added 0.7 s to the first build
and about 110 MB, and nothing to an unchanged one. If many targets need the same list, put it
in one target that they all depend on. Rules that are slow to analyse, such as C++, were not
measured.

A declared list still has three faults (tested):

- Two targets may not list each other, even if neither uses the other.
- One candidate that is broken or incompatible fails every target that lists it.
- An unused candidate's validations still run, and can fail the build.

A macro can write the list, using `__internal__.sub_packages()` as buck2's own prelude
does. Its name warns that it may change.

### Not tried

- **A lock file.** The finds are written to a checked-in file that `BUCK` loads, and
  a missing one fails the build and names the command to update it. Queries would be
  exact, but it writes to the source tree, which is [a minus][preferences].

## Finding an output

A dynamic action can declare outputs that nobody listed, and pass them to other targets
in a `DynamicValue`. Meta's own Lean rules do this, in `prelude/lean/library.bzl`.

**The hard part is sharing.** If two scripts ask for `foo.o`, it should be built once.
buck2 does not merge identical actions of different targets: their output paths differ.

| | One build of `foo.o` for | Ordinary targets can use it | Main fault |
|---|---|---|---|
| Rounds inside one target: [default-scripts][default-scripts] | all in that target | yes, if a script there asked for it | each round waits for its slowest script |
| Rounds in a BXL script: [default-scripts][default-scripts] | all, in any package | no | the same, and queries see nothing |
| Each builds its own copy | nobody | yes | repeated work |
| **Anonymous targets made by dynamic actions**: [found-outputs][found-outputs] | **all, in any package** | **yes** | **a patched buck2** |

An anonymous target is made on demand, and known by its rule and attributes, so all who
ask for the same one share it. Rules can make them, but dynamic actions may not: see
[the candidate change][anon].

In BXL, do not let one waiting anonymous target ask for the next. At about 500 waiting,
buck2 hangs, and so did the command after it.

[dynamic-deps]: ../../poc/dynamic-deps/README.md
[implied-targets]: ../../poc/implied-targets/README.md
[redo-scripts]: ../../poc/redo-scripts/README.md
[found-deps]: ../../poc/found-deps/README.md
[default-scripts]: ../../poc/default-scripts/README.md
[found-outputs]: ../../poc/found-outputs/README.md
[bxl-deps]: ../../poc/bxl-deps/README.md
[blocking-deps]: ../../poc/blocking-deps/README.md
[preferences]: preferences.md
[anon]: upstream.kb/anon-targets-in-dynamic-actions.md
[slides]: https://ndmitchell.com/downloads/slides-what_makes_buck2_special-22_may_2025.pdf
