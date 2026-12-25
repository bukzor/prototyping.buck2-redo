# Default scripts

In [redo], `default.txt.do` makes any `*.txt` file that a script asks for. Nobody declares
those files: their names are first known when a script asks. [`redo-scripts`][redo-scripts]
refuses such scripts. Can stock buck2 run `default.do` scripts, whose outputs nobody
declared?

**Yes, in two ways, and each gives something up.** In both, two scripts that ask for the
same file share one build of it, and buck2 reruns only what an edit affects.

| | [BXL][bxl-file] | [Rounds in one target][rule] |
|---|---|---|
| Build it with | `buck2 bxl` | `buck2 build` |
| An ordinary target can depend on the result | **no** | yes |
| Queries see what the scripts may use | **no** | yes, but only as whole packages |
| Scripts may ask for | any target, in any package | their package, and `deps` |
| Packages may use each other in a cycle | yes | no |
| A script fails | affects only what needs it | **stops the target's other goals too** |
| The longest chain of files that ask for each other | about 500 (**guess**: 300 worked) | about 50 |

Choose BXL for an end product that people or CI ask for by name. If other targets need the
result, choose rounds.

`glob()` is no help here. It matches source files, before anything is built, and these names
may be in a built file.

## The story

A user guide includes the help text of each command of `ship`, the tool it documents. Only
`ship` knows which commands there are.

| | |
|---|---|
| `guide/commands.do` | runs `ship commands` |
| `guide/default.txt.do` | makes the help text of any command, such as `deploy.txt` |
| `guide/guide.md.do` | asks for `commands`, then for the text of each |
| `guide/summary.md.do` | asks for the same texts |
| `//site:index.html` | an ordinary genrule that uses the guide |
| `//site:deploy.html` | an ordinary genrule that uses `deploy.txt` |

No `BUCK` file lists the commands. One mentions `deploy.txt`, only to give it to an ordinary
target:

```python
redo(
    name = "redo",
    srcs = glob(["**"], exclude = ["BUCK"]),
    goals = ["guide.md", "summary.md"],  # only rounds need these
)

pick(
    name = "deploy-help",
    output = "deploy.txt",
    redo = ":redo",
)
```

## How it works

A script runs as in [`redo-scripts`][redo-scripts]. When it asks for a file that must be
built, that attempt is thrown away, and it runs again with the file. What is new is who
makes the file, and how two scripts come to share it.

Both ways work in rounds:

1. Attempt every script that has all it asked for. At first, these are the goals.
2. **Wait for all of them to end.** Now everything that was asked for is known, so make a
   list of the new names, each once.
3. Find the script for each new name, as redo does: `a.x.y.do`, `default.x.y.do`,
   `default.y.do`, `default.do`, then the same in the directories above.
4. Repeat, until no script asks for more.

If no script has what it asked for, they wait for each other. The build fails, and names the
cycle.

- **BXL**: a script loops over the rounds. It can read a built file while it runs, which
  a rule cannot, and look up any target by name. Each attempt is an
  [anonymous target][anon], so buck2 remembers it.
- **Rounds in one target**: each round is a [dynamic action][dynamic] that reads what was
  asked for, starts the next attempts, and creates the next round.

### Using a found file in an ordinary target

A target's outputs are fixed before the build starts, so there is no `:redo[deploy.txt]`. But
a round can pass on the files it has made. `pick()` follows the rounds until the file appears,
and is an ordinary target. What uses it reruns only if that file changes.

- It finds only what some script asked for. Otherwise the build fails, and lists what there is.
- To build a file that no script asks for, add it to `goals`.
- `:redo[all]` is a directory of everything that was made.

## What it costs

**Each round waits for its slowest script.** Two chains of four files, where every other file
takes 2 s, could finish in 4 s. Both ways took about 9 s, because the slow steps never
fall in the same round. When the steps are even, or there is only one chain, nothing is lost.

This seems to be the price of sharing on stock buck2 (**guess**, by this argument). A dynamic
action knows only its own inputs. So whatever creates `foo.o` must first hear from every script
that might ask for it.

It costs no extra reruns. With nothing changed, no action runs, and a build takes 0.5 s.

## Limits

- **Rounds stop at 100.** Each is a dynamic action made by the one before, and at about 120
  buck2 makes a directory whose name is too long. A chain takes two rounds for each file, so
  its limit is about 50 files. BXL stops at 1000 rounds.
- **A default script that asks for endless new names** runs until that limit.
- **No target can use what BXL builds**: a `.bzl` file may not load a `.bxl` file.
- **Nothing was run remotely.** Every attempt has its complete inputs before it starts, which
  is what remote execution needs.
- Another package's output must be in `deps` by name, as `//guide:redo[guide.md]`. A whole
  `redo()` will not do, as it does in `redo-scripts`. BXL needs no `deps`.
- BXL finds a package's scripts only if its target is named `redo`.
- A script that lists its directory sees sources, and targets that have their own script. It
  does not see what a default script could make.
- The other [limits of `redo-scripts`][redo-limits] apply, except the one on `default.do`.

## What else was tried

- **One anonymous target per file, each waiting for the next**, in BXL. Nothing waits for a
  whole round, so the example above took 5 s. But buck2 runs at most 500 of these at once.
  With 600 files that each needed another, it hung, and so did the next command.
- **A checked-in list of the names, kept by a wrapper.** The list is exact, but it writes to
  the source tree, and each newly found link in a chain takes one more build.
- **Separate rounds for each goal.** No goal waits for another, but each builds its own copy of
  a shared file. buck2 does not merge identical actions of this kind.
- **Anonymous targets from a dynamic action.** buck2 refuses. With a small
  patch, it works better than either way here: see [`found-outputs`][found-outputs].

## Try it

```sh
mise exec -- uv run pytest poc/default-scripts/*_test.py
```

`random_edits_test.py` edits, adds, and deletes files at random, and checks each build.

By hand:

```sh
cd poc/default-scripts/workspace
cat "$(bin/buck2 bxl //redo.bxl:main -- --path guide/guide.md)"
cat "$(bin/buck2 build '//guide:redo[guide.md]' --show-full-simple-output)"
$EDITOR guide/ship    # add a command
cat "$(bin/buck2 build '//guide:redo[guide.md]' --show-full-simple-output)"
bin/buck2 log what-ran
```

[anon]: https://buck2.build/docs/rule_authors/anon_targets/
[bxl-file]: workspace/redo.bxl
[dynamic]: https://buck2.build/docs/rule_authors/dynamic_dependencies/
[found-outputs]: ../found-outputs/README.md
[redo]: https://redo.readthedocs.io/
[redo-limits]: ../redo-scripts/README.md#limits
[redo-scripts]: ../redo-scripts/README.md
[rule]: workspace/redo.bzl
