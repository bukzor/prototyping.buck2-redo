# Targets implied by files

In redo, a page is a target because its file exists, and it finds what it depends on
as it builds. In buck2, targets are listed in `BUCK` files, with their dependencies.
How close can a rule come to redo, using only what buck2 provides?

**Close, if packages depend on each other in one direction.** One target holds every
page of a package, and buck2 finds what each page really includes:

```python
pages(
    name = "pages",
    srcs = glob(["**/*.in"]),
    deps = ["//ship:deploy.txt", "//ship:pages", "//ship:rollback.txt"],
)
```

A new page needs no edit to a `BUCK` file. `deps` lists only what pages may use from
other packages, so queries can see it before anything is built.

## The story

A user guide includes the `--help` output of `ship`, the tool it documents:

```
guide/guide.md.in  ->  //guide:pages[guide.md]
  {{include intro.md}}                  another page in the package
  {{include //ship:deploy.txt}}         a genrule: the output of `ship deploy --help`
  {{include //ship:pages[support.md]}}  a page in another package
```

`//site:index.html` is an ordinary genrule that uses that one page.

## How it works

For each page, [`pages()`][pages] declares an output, a sub-target, and two steps:

1. An action scans the page, and writes the list of its includes.
2. buck2 reads that list, and [`dynamic_actions`][dynamic] creates the action that
   renders the page, with exactly those files as its inputs.

An include may itself be a page, which is scanned and rendered the same way. buck2
builds only the outputs that something needs, so an unused page costs nothing.

## What happens when

| | |
|---|---|
| nothing changed | nothing runs |
| a page changed | it is scanned and rendered again, then whatever uses it |
| a source changed, but not the text made from it | the rebuild stops there |
| a page that `index.html` does not use changed | nothing runs for `index.html` |
| a page is added | nothing runs until something includes it |
| a deleted page is still included | the build fails, and names both pages |
| an include is in another package, but not in `deps` | the same |
| pages include each other | the cycle is reported |

| Seconds, with a daemon running | |
|---|---|
| nothing changed, with 0 / 1 / 10 includes | 0.15 / 0.15 / 0.16 |
| nothing changed, in a package of 1000 pages | 0.13 |
| one unused page added to 1000 / 5000 | 0.15 / 0.19 |
| all of 1000 pages, first build | 2.4 |

These are medians of 11 builds, except the last, on a machine that was also compiling.

## Limits

- **Targets may not form a cycle, even when pages do not.** Two packages cannot use
  each other's pages. Nor can a genrule use one page and be included by another page of
  the same target. buck2 reports both as a cycle. The ways out are one target
  over both directories, or two targets with different globs.
- **Queries see packages, not pages.** `rdeps` of any page or dependency finds
  everything that uses the package. That selects too much, but misses nothing.
- **A cycle between pages is reported without their names**, only the target's.
- A directory with its own `BUCK` file is left out of the glob.
- Includes in a genrule's output are not followed, unless it is one of the `srcs`.

## Compared with redo

A redo script asks for a dependency partway through, and may use its content to decide
what to ask for next. Here the script is split in two, which costs:

- one more action for each page that is built
- a scanner that must agree with the renderer about what an include is
- choice: the scan reads only the page, so it cannot depend on what an include contains

The split belongs to this rule, not to buck2. A dynamic action can create another, so a
rule could run one whole script, let it stop at the first missing file, and run it
again with that file until it asks for nothing more. We tried that by hand and it
worked, but there is no test of it here. A script that asks for its files one at a
time then runs once more for each.

What no rule can remove is `deps`: the packages to choose from must be declared.

## Try it

```sh
mise exec -- uv run pytest poc/implied-targets/pages_test.py
```

By hand:

```sh
cd poc/implied-targets/workspace
cat "$(bin/buck2 build //site:index.html --show-full-simple-output)"
echo 'Ship is quick.' > guide/new.md.in
echo '{{include new.md}}' >> guide/guide.md.in
cat "$(bin/buck2 build //site:index.html --show-full-simple-output)"
```

[dynamic]: https://buck2.build/docs/rule_authors/dynamic_dependencies/
[pages]: workspace/pages.bzl
