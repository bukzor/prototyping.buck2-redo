# Choosing dependencies partway through a build

A buck2 action must declare its inputs before it starts. Can a rule still choose
its dependencies by reading a file, using only what buck2 provides?

**Yes, from a list of candidates.** buck2 builds only the ones chosen, knows the
real dependencies, and runs nothing when nothing has changed. But every target
that might be chosen must be named in a `BUCK` file.

[`blocking-deps`][blocking-deps] tells the same story without that list, by
imitating redo.

## The story

A user guide includes the `--help` output of `ship`, the tool it documents:

```
guide/guide.md.in  ->  guide.md
  {{include //ship:deploy.txt}}  ->  the output of `ship deploy --help`
```

## Try it

```sh
mise exec -- uv run pytest poc/dynamic-deps/guide_test.py
```

By hand:

```sh
cd poc/dynamic-deps/workspace
cat "$(bin/buck2 build //guide:guide.md --show-full-simple-output)"
$EDITOR ship/ship guide/guide.md.in   # change the help text, or the includes
cat "$(bin/buck2 build //guide:guide.md --show-full-simple-output)"
```

## How it works

[`page()`][page] splits the work where a redo script would wait:

1. An action scans the page, and writes the list of its includes.
2. buck2 reads that list, and [`dynamic_actions`][dynamic] creates the second
   action with exactly those outputs as its inputs.
3. That action renders the page.

A generated page may have includes of its own, as `//help:all.txt` does. It is a
`page()` too, so each level is scanned once the level below is built.

## Compared with blocking-deps

| | here | `blocking-deps` |
|---|---|---|
| New include | must be in `may_include` | just works |
| The script | split in two: scan, render | one, and waits as it goes |
| Nothing changed, 0 / 1 / 10 includes | 0.14 / 0.14 / 0.14 s | 0.21 / 0.43 / 0.45 s |
| Queries such as `rdeps` | see every candidate | see nothing |
| Cycle | always reported, even if only possible | reported if every step is a `redo()` rule; otherwise hangs |
| Needs a wrapper to pass the time | no | yes |
| After the daemon restarts | reruns everything | remembers |

[blocking-deps]: ../blocking-deps/README.md
[dynamic]: https://buck2.build/docs/rule_authors/dynamic_dependencies/
[page]: workspace/page.bzl
