# An output that nobody declared

In [redo], a script can ask for `foo.o`, and `default.o.do` makes it. No file says that
`foo.o` exists, and `glob()` cannot help, since it finds only source files. Could a target
depend on an output that nobody declared, such as one made by `default.o.do`, and share it?

**Yes, with a small patch to buck2: about 130 changed lines of Rust, ignoring
whitespace.** Two packages that ask for the same `lib/util.o` get one build of it, and
buck2 tracks what went into it. Stock buck2 refuses: "Not allowed to call `anon_targets` in
this context".

This is about new outputs. To find an existing target by its name, see
[`found-deps`][found-deps].

## How it works

Stock buck2 has both halves:

- A [dynamic action][dynamic] reads a file that the build made, and then creates more
  actions.
- An [anonymous target][anon] is created by a rule, not a `BUCK` file. It is known by its
  rule and its attributes, so all who ask for the same one share it.

But a dynamic action may not create anonymous targets. [`anon-targets.patch`][patch], for
buck2 `2026-12-15`, allows it: buck2 now waits for them after the function returns, as it
already does for a rule.

[`redo.bzl`][rule] runs scripts as [`redo-scripts`][redo-scripts] does, with one
difference: each output is an anonymous target, known by its path and by the package that
holds its script.

1. An action runs `app.do`. It asks for `../lib/util.o`, and stops.
2. A dynamic action reads that request, finds `lib/default.o.do`, and creates the
   anonymous target `lib/util.o`.
3. That runs its own script, which may ask for more. `lib/gen.o` needs `gen.c` and
   `gen.h`, which are built too.
4. `app.do` runs again, with `lib/util.o` as an ordinary input.

## What happens when

| | |
|---|---|
| nothing changed | nothing runs |
| a header changed | the objects that use it, then the programs that link them |
| a list of objects changed | the new ones are built, with no edit to a `BUCK` file |
| an output came out the same | nothing more runs |
| `util.o.do` is added | it replaces `default.o.do` for that file |
| outputs need each other | the cycle is reported, with their paths |
| no script makes a file, or its package is not in `deps` | the build fails, and names both |
| a script fails | the build fails, names the output, and shows the messages |
| the daemon restarts | everything runs again |

## Limits

- Each package still lists the packages it may ask, in `deps`, and they may not form a
  cycle. In return, `rdeps` finds everything that a source may affect.
- `uquery` and `cquery` see those packages, not the outputs. `aquery` shows their actions.
  `buck2 debug anon-targets` misses them; later versions of buck2 do not have that command.
- A script runs again from the start for each round of built files that it asks for.
- A script that asks for a longer name each time stops when the name is too long, after
  about 120 rounds. If the names never grew, it would not stop (a guess).
- Nobody can build `//lib:util.o` by name, unless a `BUCK` file has a `redo()` for it.
- Every action has its complete inputs before it starts, so remote execution should work.
  That is a guess: it was not tested.
- With the patch, all dynamic actions run differently, not just these. A port of it to
  buck2's `main` changed no result in the related tests, nor speed or memory: see the
  [draft][draft]. This version was only compared on 91 commands.
- The limits of [`redo-scripts`][redo-scripts] apply too, except that `default` scripts
  work.

## Try it

Building buck2 needs [rustup], and some patience: see [`patched-buck2`][patched]. This
patch and the one in `found-deps` change the same code, so each needs its own clone.

```sh
git clone --depth 1 --branch 2026-12-15 https://github.com/facebook/buck2 trash/buck2-outputs
git -C trash/buck2-outputs apply "$PWD"/poc/found-outputs/anon-targets.patch
(cd trash/buck2-outputs && CARGO_PROFILE_DEV_DEBUG=0 cargo build --bin buck2)
export PATCHED_BUCK2="$PWD/trash/buck2-outputs/target/debug/buck2"
mise exec -- uv run pytest poc/found-outputs/*_test.py
```

Without `PATCHED_BUCK2`, the tests are skipped. `random_edits_test.py` edits, adds and
deletes files at random, and checks each build. It also breaks the tracking on purpose, to
show that it would notice.

[anon]: https://buck2.build/docs/rule_authors/anon_targets/
[dynamic]: https://buck2.build/docs/rule_authors/dynamic_dependencies/
[draft]: https://github.com/bukzor/buck2/pull/3
[found-deps]: ../found-deps/README.md
[patch]: anon-targets.patch
[patched]: ../patched-buck2/README.md
[redo]: https://redo.readthedocs.io/
[redo-scripts]: ../redo-scripts/README.md
[rule]: workspace/redo.bzl
