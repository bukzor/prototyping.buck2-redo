# Depending on things outside a buck2 project

buck2 only notices changes to files inside its project. Can a rule depend on
something outside, such as `/etc/hostname`, and rerun only when it changes, as
[redo] rules can with `redo-ifchange`?

**Yes, with a pair of small rules per outside file and a 13-line wrapper.** The
expensive work is skipped while the outside thing is unchanged, and edits show
up in the next build. The price is one trivial action per outside
thing on every build, and some limits [listed below](#limits).

## Try it

Needs Linux and [mise], which installs the pinned buck2 and uv. From the top of
the repo:

```sh
mise install
# which rules rerun, and when
mise exec -- uv run pytest poc/external-deps/rebuilds_test.py
# what it costs
PYTHONPATH=. mise exec -- uv run python poc/external-deps/benchmark.py
```

By hand:

```sh
cd poc/external-deps/workspace
bin/buck2 build //upstream:banner.txt
bin/buck2 log what-ran                   # everything
bin/buck2 build //upstream:banner.txt
bin/buck2 log what-ran                   # only now.txt and release.stat
$EDITOR ../out-of-tree/release.txt       # change BUILD_DATE, or VERSION
bin/buck2 build //upstream:banner.txt
bin/buck2 log what-ran                   # only what the edit reaches
```

`log what-ran` can lag the build by a moment. The tests avoid that by reading
each build's own `--event-log`.

## How it works

```
bin/buck2 -> now.txt -> release.stat -> release -> version.txt -> banner.txt
             the time   stat            sha256     the work
```

- [`bin/buck2`][wrapper] passes the current time to buck2 as a config value. It
  knows nothing about dependencies.
- [`now.txt`][build] holds that time, so it changes on every build, and
  whatever depends on it reruns.
- [`external_file`][external] makes two stamps: a stat, taken on every build,
  and a hash, taken only when the stat changes.
- The work depends on the hash, and reads the outside file directly. buck2
  skips a rule whose inputs came out unchanged, so it runs only when the
  content does change.

| Edit to the outside file | stat | hash | `version.txt` | `banner.txt` |
|---|---|---|---|---|
| none | runs | | | |
| `touch` | runs | runs | | |
| an unrelated line | runs | runs | runs | |
| the version | runs | runs | runs | runs |

`external_stamp` is the general form. Its stamp is the output of any command,
which covers things that are not files, such as `command -v some-tool`.

| redo | here |
|---|---|
| `redo-ifchange /etc/hostname` | `external_file("hostname", "/etc/hostname")` |
| `redo-ifcreate /etc/hostname` | the same: absence is part of the stamp |
| `redo-always` | depend on `//:now.txt` |
| `redo-stamp` | nothing to do: buck2 always compares outputs |

## Cost

Median build time in ms with one 300 MB outside file, by how it is tracked:

| | unchanged | touched |
|---|---|---|
| stat only (a `touch` reruns the work) | 199 | 210 |
| hash only | 432 | 430 |
| **`external_file`**: stat, then hash | **200** | 445 |
| copy it into the build | 583 | 570 |

These are from one 12-core WSL2 machine. `benchmark.py` reproduces them.

## Limits

- **A forgotten stamp goes stale silently.** buck2 does not check which outside
  files a rule reads.
- **Builds must go through `bin/buck2`.** Without it, rules that need the time
  fail with a message saying so. Other rules are unaffected.
- **Outside dependencies are declared up front.** redo can discover them while
  a rule runs.
- **Each check is a process.** redo stats files within its own.
- **Local execution only.** On a remote worker, a stamp would describe the
  worker's files.
- **A new daemon rebuilds everything.** buck2 keeps no record of local actions
  after its daemon exits. redo keeps its records on disk.

## Alternatives

- **Read the file with no stamp, or through a symlink in the project.** Both go
  stale. The tests check this, so they will say if a later buck2 fixes it.
- **Include the file in `.buckconfig`.** buck2 rereads it only when some other
  config changes, and it must be in config syntax.
- **An action that rewrites its own input**, so that each build dirties the
  next. This needs no wrapper, and was about 75 ms faster per build. It writes
  to the source tree, though, and the time cannot be pinned for a repeatable
  build, as `NOW=... bin/buck2 build` does here.
- **Have the wrapper hash the files**, and pass the hashes as config. Unchanged
  files then run no actions at all. But the wrapper must know the dependencies,
  or spend a query asking buck2 for them, which took longer than running the
  stamps did.

[redo]: https://redo.readthedocs.io/
[mise]: https://mise.jdx.dev/
[wrapper]: workspace/bin/buck2
[build]: workspace/BUCK
[external]: workspace/external.bzl
