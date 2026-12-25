# buck2 behavior

Observed with the version pinned in `mise.toml`, 2026-12-15. How buck2 treats
files outside the project is in the [external-deps README][external-deps].

## Rebuilding

- An action reruns only when its declared inputs change. There is no
  `redo-always`.
- An action cannot gain inputs once it has started: buck2 builds them all first,
  and gives the running action no way to ask for more.
- An action whose output comes out the same stops the rebuild there.
- Changing a `-c` value does not restart the daemon.
- A new daemon reruns everything.

## Nested builds

An action can run `buck2 build`, and shares the outer build's daemon. If the
config differs, or any file changed since the outer build began, buck2 refuses: "Recursive invocation of Buck, with a
different state". A cycle through nested builds hangs.

Nested builds are not held to the outer build's job limit: a chain of five
finishes with `build.threads = 2`.

## Remembering the last run

`no_outputs_cleanup = True` leaves an action's old outputs in place when it
reruns, even under a new daemon. By default an output's path depends on its
content. Declare it with `has_content_based_path = False` to find it again.

## Writing genrules

- They run in a directory under `buck-out`. Set `repo_relative_root = True` to
  run from the project root, as `../` paths need.
- `$(cat $(location :x))` does not parse. Pass `$(location :x)` to a command as
  an argument instead.
- `: $(location :x);` declares a dependency without reading it.
- A dependency in another package needs `visibility`.

## Config

- `-c KEY=VALUE` and `<file:...>` includes split at the first `=`, so a path
  containing `=` breaks them. This is why the tests avoid `$TMPDIR`.
- An include whose path starts with `../` is refused. An absolute one works.

## Dynamic actions

- One target's actions may depend on each other in any order found during the
  build. A cycle is reported, but by target and number, not by output name.
- Targets may not form a cycle, even when their actions do not.
- A dynamic action can create another, so a rule can rerun a script with more
  inputs until it asks for nothing more. See [redo-scripts][redo-scripts].

## Dep files

- buck2 strips each line, and ignores one that matches no tagged input. A change
  to that input is then missed.
- `buck2 log what-ran` lists actions that a dep file let it skip, as `dep_file`.

## BXL

- In `bxl.dynamic_actions`, `analysis()` gives any target's outputs. Using them
  as inputs builds them. `visibility` is not checked.
- A script named by a plain string is not an input, so editing it reruns
  nothing. Use `ctx.fs.source()`.
- Calling `bxl.anon_rule` in a `.bzl` file crashes the daemon. Fixed upstream on
  2026-12-22, after our pinned version.

## Seeing what ran

`buck2 log what-ran` can lag the build by a moment. For an exact answer, build
with `--event-log PATH`, then run `buck2 log what-ran PATH`.

[redo-scripts]: ../../poc/redo-scripts/README.md
[external-deps]: ../../poc/external-deps/README.md
