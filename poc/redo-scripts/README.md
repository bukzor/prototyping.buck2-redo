# Redo scripts

A [redo] script asks for a dependency at the moment it finds that it needs one, with
`redo-ifchange`. Can buck2 run such scripts, and track what they ask for, with no
nested builds, no wrapper, and no patch?

**Yes, by running a script again each time it asks for something new.** The scripts
look like redo's, and nothing they do with `redo-ifchange` leaves a stale output:

```sh
redo-ifchange intro.md ../ship/commands.txt
cat intro.md
while read -r command; do
  redo-ifchange "../ship/$command.txt"
  cat "../ship/$command.txt"
done < ../ship/commands.txt
```

The price is that **a script must be safe to stop and run again**, and one that asks for
50 files one at a time runs 51 times.

## The story

A user guide includes the help text of each command of `ship`, the tool it documents.
`ship` itself says which commands there are, so [the guide][guide] cannot know what it
needs until the list of commands is built.

| | |
|---|---|
| `guide/guide.md.do` | the script above, as `//guide:redo[guide.md]` |
| `ship/commands.txt.do` | runs `ship commands` |
| `//ship:deploy.txt` | an ordinary genrule: the output of `ship deploy --help` |
| `//site:index.html` | an ordinary genrule that uses the guide |

One [`redo()`][rule] target holds all the scripts of a package. A new `.do` file needs no
edit to a `BUCK` file, but other packages and targets must be in `deps`:

```python
redo(
    name = "redo",
    srcs = glob(["**"], exclude = ["BUCK"]),
    deps = ["//ship:deploy.txt", "//ship:redo", "//ship:rollback.txt"],
)
```

## How it works

1. An action runs the script in a scratch directory that holds only the script.
2. If the script asks for a file that is not there, `redo-ifchange` writes down its path
   and fails. Whatever else the script did is thrown away.
3. buck2 reads the paths, and a [dynamic action][dynamic] runs the script again. Those
   files are now inputs, so buck2 builds them first. They are copied into the scratch
   directory at the same relative paths as in the project.
4. When a script ends with nothing left to ask for, its output is the target's.

Every attempt has its complete inputs before it starts, which is what remote execution
needs. That was not tested.

As in redo, `$1` is the target, `$3` is a file to write to instead of stdout, and a
script without a `#!` line is run by `sh -e`. `$2` is the same as `$1`, since there are no
`default` scripts.

## What happens when

| | |
|---|---|
| nothing changed | nothing runs |
| a dependency changed | the attempts that had it run again, not the earlier ones |
| a dependency came out the same | nothing more runs |
| a script no longer asks for something | it is no longer a dependency |
| scripts ask for each other | the cycle is reported |
| a script asks for something not in its package or `deps` | the build fails, and names both |
| a script fails with all that it asked for | the build fails, with its messages |

## When a script is careless

| The script | |
|---|---|
| ignores the status of `redo-ifchange` | correct |
| asks in a pipeline, a subshell, or the background | correct |
| fails because it went on without the file | correct: it runs again with the file |
| uses `redo-always`, `redo-ifcreate` or `redo-stamp` | the build fails, even if it ignores that |
| reads a project file by its relative path, without asking | it is not there |
| hides that error, or tests whether the file exists | **wrong**, but the same every time |
| asks in the background, with its output redirected, and does not wait | the same |
| reads an absolute path, the network, or the clock | **stale**, as in any buck2 action |

## What it costs

Seconds, with a daemon running, on a busy machine. The script copies N small files:

| | N = 1 | 10 | 50 |
|---|---|---|---|
| **asking one at a time:** first build | 0.3 | 1.6 | 21 |
| the first file changed | 0.2 | 1.5 | 19 |
| the last file changed | 0.2 | 0.4 | 0.7 |
| **asking for all at once:** first build | 0.3 | 0.4 | 0.5 |
| any file changed | 0.2 | 0.3 | 0.4 |
| **either:** nothing changed | 0.15 | 0.16 | 0.15 |

One at a time is quadratic, because each attempt repeats the ones before it. So a script
should ask for all that it can at once, and do slow work last.

Remembering what the last build asked for, and asking for all of it first, cut the 19 s
to 1 s. It is left out because it can report a cycle that is gone: when `a` used `b`, and
now `b` uses `a`. It also needs a file that buck2 does not know about.
`no_outputs_cleanup` does not help, since each attempt can see only its own old output.

## Compared with blocking-deps

| | here | [`blocking-deps`][blocking-deps] |
|---|---|---|
| Each script | runs once for each round of requests | runs once, and waits |
| It must be safe to stop and run again | yes | no |
| Needs | nothing else | nested builds, a wrapper, and a clock |
| Nothing changed | no action runs | one action runs for each `redo()` |
| Cycle | always reported | some hang |
| May ask for | its package, and `deps` | any target |
| Queries such as `rdeps` | see all it may ask for | see nothing |
| After the daemon restarts | reruns everything | remembers |

## Limits

- Packages may not use each other in a cycle, and other limits of targets that hold a
  whole package: see [`implied-targets`][implied-targets].
- `default.do` scripts are refused: buck2 must know a target's outputs before it runs
  anything, and only a request could say which ones such a script would make.
- A target is one file, not a directory.
- Another package's directory is not there until the script has asked for a file in it.
- What an unfinished attempt printed is not shown.
- Only a script's own directory is private. It can still change files elsewhere.

## Try it

```sh
mise exec -- uv run pytest poc/redo-scripts/redo_test.py
```

One test compares the guide with what redo makes from the same scripts. It is skipped if
`redo` is not installed.

By hand:

```sh
cd poc/redo-scripts/workspace
cat "$(bin/buck2 build '//guide:redo[guide.md]' --show-full-simple-output)"
$EDITOR ship/ship guide/guide.md.do
cat "$(bin/buck2 build '//guide:redo[guide.md]' --show-full-simple-output)"
bin/buck2 log what-ran
```

[blocking-deps]: ../blocking-deps/README.md
[dynamic]: https://buck2.build/docs/rule_authors/dynamic_dependencies/
[guide]: workspace/guide/guide.md.do
[implied-targets]: ../implied-targets/README.md
[redo]: https://redo.readthedocs.io/
[rule]: workspace/redo.bzl
