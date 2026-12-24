# Teaching buck2 what an action found it needs

In [`blocking-deps`][blocking-deps], an action builds what it needs with nested
`buck2 build`s, but buck2 never learns of those dependencies, so the scripts
must recheck them on every build. Could a small patch to buck2 fix that?

**Yes, but it is not a patch to send upstream.** With 88 more lines, buck2 itself
reruns the action when something it found has changed, and an unchanged build runs
nothing. But it can miss a change if a script picks its own platform, cycles still
hang, and buck2's queries cannot see these dependencies. buck2 [leaves such
dependencies out on purpose][anon-targets], for that last reason.

A second patch, of 22 lines, lets files be saved while nested builds run. That is
a better candidate, but it is not complete.

## The patches

Both are for buck2 `2026-12-15`, and touch different files. Either works alone.

- [`discovered-targets.patch`][patch-a]: if an action has an output named
  `discovered-targets`, buck2 reads target labels from it once the action has
  succeeded, and records their default outputs as dependencies of the action. A
  real version would be a parameter of `ctx.actions.run`, not a file name.
- [`join-parent.patch`][patch-b]: a nested build uses the files as its parent saw
  them, instead of looking for changes. Without it, saving any file in the
  project while a build runs makes buck2 refuse the nested one: "Recursive
  invocation of Buck, with a different state".

## Try it

Building buck2 needs [rustup]. Here it took about 25 minutes, 5 GB of memory and
3 GB of disk.

```sh
git clone --depth 1 --branch 2026-12-15 https://github.com/facebook/buck2 trash/buck2
git -C trash/buck2 apply "$PWD"/poc/patched-buck2/*.patch
(cd trash/buck2 && CARGO_PROFILE_DEV_DEBUG=0 cargo build --bin buck2)
export PATCHED_BUCK2="$PWD/trash/buck2/target/debug/buck2"
mise exec -- uv run pytest poc/patched-buck2/guide_test.py
```

Without `PATCHED_BUCK2`, the tests that need it are skipped.

With both patches, the unit tests of the four buck2 crates that they touch pass.
buck2's integration tests were not run.

## How it works

The guide is the one in `blocking-deps`. Its [`redo()`][rule] rule no longer
needs a record, hashes, or a wrapper that passes the time:

1. [`render`][render] calls [`buck2-redo-ifchange`][ifchange] on reaching an
   include. That runs a nested `buck2 build`, prints the output's path, and adds
   the label to `discovered-targets`.
2. When the script is done, the patched buck2 requests those targets on behalf of
   the action. They are already built, so this only records the dependency.
3. Such an action skips buck2's caches of earlier results. They go by declared
   inputs alone, so they would answer a rerun with the old output.

## What happens when

| | |
|---|---|
| nothing changed | nothing runs, and more includes do not make it slower |
| an included text changed | it is rebuilt, then the guide |
| its source changed, but not the text | only the include is rebuilt |
| an include is deleted or fails to build | the build fails, and recovers once that is fixed |
| the daemon restarts | the guide is rendered again |
| a file is saved during a build | that build finishes, and the next one sees the edit |
| a nested build has other `-c` options | buck2 refuses it, as before |

## Limits of `discovered-targets.patch`

- **It misses changes if the script picks a platform.** The dependency is recorded
  for the default platform. If the script passes `--target-platforms`, a change
  that affects only that platform goes unnoticed.
- **An include does not get the guide's platform**, as a declared dependency would.
  Build the guide for another platform, and its includes are still built for the
  default one.
- **A cycle hangs**, even one that `blocking-deps` would report.
- **Queries do not see these dependencies.** `rdeps` will not say that the guide
  uses `//ship:deploy.txt`, so a tool that asks what a change affects gets a wrong
  answer.
- **The script must build a target before listing it.** If it only lists one, it
  may have read an older output, and nothing will rerun it.

## Limits of `join-parent.patch`

- **A build in a second terminal can still break the first.** If it starts after a
  file was saved, buck2 has already moved on to the new files, and refuses the
  first build's nested builds as before.
- **Too much counts as having a parent.** A process that outlives the action that
  started it is taken for part of any other build that happens to be running, and
  then does not look for changes either.
- **An edit that is undone during a build can stick**, but buck2 does that without
  the patch too: if a rule reads a file between the edit and the undo, its output
  keeps the edit.

## What an upstream version would take

These sizes are estimates.

- `discovered-targets.patch`: about 300 lines with tests. It needs a parameter in
  place of the file name, the exact platform of each nested build, and an error
  for a cycle. None of that helps queries, which is the objection that matters.
- `join-parent.patch`: about 150 lines with tests. The nested build should run on
  its parent's own version of the files, even when buck2 has since moved on, and
  should name its parent rather than only the daemon.

[anon-targets]: https://buck2.build/docs/rule_authors/anon_targets/
[blocking-deps]: ../blocking-deps/README.md
[ifchange]: workspace/bin/buck2-redo-ifchange
[patch-a]: discovered-targets.patch
[patch-b]: join-parent.patch
[render]: workspace/guide/render
[rule]: workspace/redo.bzl
[rustup]: https://rustup.rs/
