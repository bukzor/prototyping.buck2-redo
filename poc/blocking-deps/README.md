# Finding dependencies while an action runs

A [redo] script can ask for a dependency at the moment it finds that it needs
one: `redo-ifchange` builds it, waits, and records it for next time. A buck2
action must declare its inputs before it starts. Can it work like redo anyway?

**Yes, with a custom rule and two short scripts.** A script can build what it
needs as it goes, and reruns only when something it used has changed. The price
is about a quarter of a second for each such rule on every build, and **some
dependency cycles hang** instead of being reported.

## The story

A user guide includes the `--help` output of `ship`, the tool it documents:

```
guide/guide.md.in  ->  guide.md
  {{include //ship:deploy.txt}}  ->  the output of `ship deploy --help`
```

Whoever writes the guide adds an include and expects it to work, without
editing a `BUCK` file. An included text may have includes of its own, so they
cannot all be found before anything is built.

## Try it

```sh
mise exec -- uv run pytest poc/blocking-deps/guide_test.py
```

By hand:

```sh
cd poc/blocking-deps/workspace
cat "$(bin/buck2 build //guide:guide.md --show-full-simple-output)"
$EDITOR ship/ship guide/guide.md.in   # change the help text, or the includes
cat "$(bin/buck2 build //guide:guide.md --show-full-simple-output)"
```

## How it works

- [`guide/render`][render] calls [`buck2-redo-ifchange`][ifchange] on reaching
  an include. That runs a nested `buck2 build`, prints the output's path, and
  adds the target and a hash of its content to a record.
- It also notes what it is waiting for, under `buck-out/redo-waits`. If following
  those notes leads back to itself, it reports the cycle and fails.
- [`redo()`][rule] makes one action, which runs [`bin/redo`][redo-script] on
  every build. It rebuilds the recorded targets, compares hashes, and runs
  `render` only if one differs or a declared input changed.
- The record is an output of that same action. `no_outputs_cleanup` leaves it
  in place for the next run, so nothing is written to the source tree.
- Nested builds share the outer build's daemon and its work. Two rules that
  want the same target build it once.

`buck2 log what-ran` therefore lists every `redo()` rule on every build, even
where the script itself was skipped.

| redo | here |
|---|---|
| `guide.md.do` | `redo(name = "guide.md", script = "render")` |
| `redo-ifchange X` | `bin/buck2-redo-ifchange //X`, which prints X's path |
| `.redo/` | the `redo-record` output |

## Limits

- **A cycle hangs if it passes through any other kind of rule**, such as a
  `genrule` that depends on the guide. Only `redo()` rules note what they wait
  for, and buck2 sees unrelated builds that wait for each other.
- **buck2's queries cannot see these dependencies**, so `rdeps` will not say
  that the guide uses `//ship:deploy.txt`.
- **Checking takes a nested build.** With nothing to do, a build took 0.21 s for
  a rule with nothing recorded, and about 0.45 s with one target or ten.
- **Saving any file in the project can fail a build that is running.** buck2
  refuses a nested build if a file has changed since the outer one began.
  Building again works.
- **A nested build needs the same config as the outer one**, or buck2 refuses
  it. The rule passes on the time, but not other `-c` options.
- **Builds must go through `bin/buck2`**, which supplies the time.
- **Local execution only**, and each recorded output must be a single file.

## Alternative

[`dynamic-deps`][dynamic-deps] builds the same guide with buck2's own dynamic
actions, and compares the two. It is faster and buck2 knows the dependencies,
but every possible include must be listed in a `BUCK` file.

[dynamic-deps]: ../dynamic-deps/README.md
[redo]: https://redo.readthedocs.io/
[render]: workspace/guide/render
[ifchange]: workspace/bin/buck2-redo-ifchange
[redo-script]: workspace/bin/redo
[rule]: workspace/redo.bzl
