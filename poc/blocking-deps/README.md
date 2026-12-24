# Finding dependencies while an action runs

A [redo] script can ask for a dependency at the moment it finds that it needs
one: `redo-ifchange` builds it, waits, and records it for next time. A buck2
action must declare its inputs before it starts. Can it work like redo anyway?

**Yes, with a custom rule and two short scripts.** A script can build what it
needs as it goes, and reruns only when something it used has changed. The price
is about 0.13 seconds per recorded dependency on every build, and **a dependency
cycle hangs** instead of being reported.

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
- [`redo()`][rule] makes one action, which runs [`bin/redo`][redo-script] on
  every build. It rebuilds each recorded target, compares hashes, and runs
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

- **A cycle hangs.** buck2 sees two unrelated builds, each waiting for the
  other. redo reports it.
- **buck2's queries cannot see these dependencies**, so `rdeps` will not say
  that the guide uses `//ship:deploy.txt`.
- **Checking is serial**, one nested build per recorded dependency. A build with
  nothing to do took 0.16 s with none, 0.30 s with one, and 1.4 s with ten.
- **A nested build needs the same config as the outer one**, or buck2 refuses
  it. The rule passes on the time, but not other `-c` options.
- **Builds must go through `bin/buck2`**, which supplies the time.
- **Local execution only**, and each recorded output must be a single file.

## Alternative

**Dynamic actions** (`ctx.actions.dynamic_output_new`) let buck2 read one
action's output and then choose the next action's inputs. buck2 would know the
real dependencies. The script would have to be split wherever it now waits. Not
tried here.

[redo]: https://redo.readthedocs.io/
[render]: workspace/guide/render
[ifchange]: workspace/bin/buck2-redo-ifchange
[redo-script]: workspace/bin/redo
[rule]: workspace/redo.bzl
