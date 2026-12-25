# Redo scripts

A [redo] script asks for a dependency at the moment it finds that it needs one, with
`redo-ifchange`. Can buck2 run such scripts, and track what they ask for, with no
nested builds, no wrapper, and no patch?

**Yes, by running a script again each time it asks for a new built file.** The scripts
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
50 built files one at a time runs 51 times. Asking for source files costs no extra runs.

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

1. An action runs the script in a scratch directory, laid out like the project. Every
   file that it may ask for is there by name, but cannot be read.
2. When the script asks for a source, `redo-ifchange` puts the real file in place, and
   adds it to a list, a buck2 [dep file][dep-files]. After that, buck2 ignores changes to
   the sources that are not on the list.
3. When it asks for a file that must be built, `redo-ifchange` writes down its path and
   fails. Whatever else the script did is thrown away.
4. buck2 reads the paths, and a [dynamic action][dynamic] runs the script again, with
   those files in place from the start. They are now inputs, so buck2 builds them first.
5. When a script ends with nothing left to ask for, its output is the target's.

Every attempt has its complete inputs before it starts, which is what remote execution
needs. That was not tested.

As in redo, `$1` is the target, `$3` is a file to write to instead of stdout, and a
script without a `#!` line is run by `sh -e`. `$2` is the same as `$1`, since there are no
`default` scripts.

## What happens when

| | |
|---|---|
| nothing changed | nothing runs |
| a built dependency changed | the attempts that had it run again, not the earlier ones |
| a source that the script asked for changed | all its attempts that asked for it run again |
| a source that it did not ask for changed | nothing runs |
| a file is added, deleted, or renamed | every script that could list it runs again |
| a dependency came out the same | nothing more runs |
| a script no longer asks for something | it is no longer a dependency |
| scripts ask for each other | the cycle is reported |
| a script asks for something not in its package or `deps` | the build fails, and names both |
| a script fails with all that it asked for | the build fails, with its messages |

## Listing files

`ls`, `*.md`, and `[ -e intro.md ]` work, and what they say is tracked. A script sees all
that it may ask for: the files and targets of its package, and of its `deps`. That
includes targets that are not built yet, where redo shows only the ones that are, so the
answer does not depend on what was built before. A script does not see its own target.

So `for f in *.md` finds the targets too. Two scripts that each ask for every `*.md`,
and each make one, form a cycle.

Only names are right. The size, date, and mode of a file mean nothing until the script
has asked for it.

## When a script is careless

| The script | |
|---|---|
| ignores the status of `redo-ifchange` | correct |
| asks in a pipeline or a subshell, or in the background and waits | correct |
| fails because it went on without the file | correct: it runs again with the file |
| uses `redo-always`, `redo-ifcreate` or `redo-stamp` | the build fails, even if it ignores that |
| reads a file without asking, or before the request returns | "Permission denied" |
| hides that error, or uses the size or date of such a file | **wrong** |
| looks for the project in the directories above, as many tools do | **stale** |
| reads an absolute path, the network, or the clock | **stale**, as in any buck2 action |

The scratch directory is under `buck-out`, so it is inside the project. git is told not
to look above it, and a script that runs `git describe` fails. Other tools that search
upwards for a config file will find the project's, and buck2 will not know.

## What it costs

Seconds, with a daemon running. The script copies N small files:

| | N = 1 | 10 | 50 |
|---|---|---|---|
| **sources, one at a time:** first build | 0.3 | 0.4 | 1.1 |
| any file changed | 0.2 | 0.4 | 1.1 |
| **sources, all at once:** first build | 0.3 | 0.3 | 0.6 |
| any file changed | 0.2 | 0.3 | 0.5 |
| **built files, one at a time:** first build | 0.3 | 1.5 | 15 |
| the first file changed | 0.3 | 1.5 | 15 |
| the last file changed | 0.3 | 0.4 | 0.9 |
| **built files, all at once:** first build | | | 0.3 |
| any file changed | | | 0.3 |
| **any of these:** nothing changed | 0.15 | 0.15 | 0.15 |

The built files were there already, so this is only the cost of the script that asks. In
a package of 1000 sources, a script that asks for one takes 0.4 s.

Asking for built files one at a time is quadratic, because each attempt repeats the ones
before it. So a script should ask for all that it can at once, and do slow work last.

Remembering what the last build asked for, and asking for all of it first, would avoid
most attempts. It is left out because it can report a cycle that is gone: when `a` used
`b`, and now `b` uses `a`. It also needs a file that buck2 does not know about.
`no_outputs_cleanup` does not help, since each attempt can see only its own old output.

## Compared with blocking-deps

| | here | [`blocking-deps`][blocking-deps] |
|---|---|---|
| Each script | runs once more for each round of built files | runs once, and waits |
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
- `default.do` scripts are refused. Only a request could say which files such a script
  would make. A dynamic action can declare them that late, but two scripts here could
  not share one build of the same file. [`default-scripts`][default-scripts] shows two
  ways around that, and [`found-outputs`][found-outputs] a patch to buck2 that allows it.
- A script can ask for about 120 built files one at a time. Then the build fails with
  "Filename too long", because buck2 puts each attempt in a longer path. 100 worked, and
  135 failed. Asking for several at once counts as one.
- A target is one file, not a directory.
- A script that writes nothing makes an empty file, where redo makes none. buck2 needs an
  output, and failing would break scripts such as `all.do`, which only ask for others.
- If a dependency fails to build, so does the script: `redo-ifchange x || fallback` cannot
  work.
- Adding a file runs every script of its package again, and of the packages that use it.
  Where the output is the same, the rebuild stops there.
- Scripts do not run as root, for whom no file is unreadable.
- A tab or a newline in a file's name is refused.
- What an unfinished attempt printed is not shown.
- Only a script's own directory is private. It can still change files elsewhere.

## Try it

```sh
mise exec -- uv run pytest poc/redo-scripts/*_test.py
```

`random_edits_test.py` edits, adds, and deletes files at random, and checks each build. One
other test compares the guide with what redo makes from the same scripts. It is skipped if
`redo` is not installed.

By hand:

```sh
cd poc/redo-scripts/workspace
cat "$(bin/buck2 build '//guide:redo[guide.md]' --show-full-simple-output)"
$EDITOR ship/ship guide/guide.md.do
cat "$(bin/buck2 build '//guide:redo[guide.md]' --show-full-simple-output)"
bin/buck2 log what-ran
```

[default-scripts]: ../default-scripts/README.md
[found-outputs]: ../found-outputs/README.md
[blocking-deps]: ../blocking-deps/README.md
[dep-files]: https://buck2.build/docs/rule_authors/dep_files/
[dynamic]: https://buck2.build/docs/rule_authors/dynamic_dependencies/
[guide]: workspace/guide/guide.md.do
[implied-targets]: ../implied-targets/README.md
[redo]: https://redo.readthedocs.io/
[rule]: workspace/redo.bzl
