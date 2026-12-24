# A rule that finds its dependencies during the build

A [BXL script][bxl-deps] can build whatever a page turns out to include, but no
target can depend on the page. Could a small patch give a rule the same ability?

**Yes, with about 200 lines of Rust.** The guide is an ordinary target, buck2
tracks what it really includes, and cycles are reported. The catch is the
maintainers' [known objection][upstream]: queries cannot see what was found. So the
target must declare where its finds may be:

```python
page(
    name = "guide.md",
    src = "guide.md.in",
    within_view = ["//ship/..."],
)
```

## How it works

[`dynattrs-dep.patch`][patch], for buck2 `2026-12-15`, adds `dynattrs.dep()`. A
dynamic action passes it a label, and its function gets a `Dependency`, as from
`attrs.dep()`. [`page.bzl`][page] uses it in three steps, for each page:

1. An action scans the page and writes the labels it includes to a file.
2. A dynamic action reads that file and passes the labels to a second one.
3. The second one gets those targets, and uses their outputs as inputs.

buck2 finds dependencies between actions, never inside one. So every action has its
complete inputs before it starts, which is what remote execution and shared caches
need. Neither was tested here.

## What happens when

| | |
|---|---|
| nothing changed | nothing runs |
| an included text changed | the guide is rendered again, then what uses it |
| its source changed, but not the text | only the include is rebuilt |
| pages include each other, even through a `genrule` | the cycle is reported |
| an include is deleted, not visible, or incompatible | the build fails |
| an include is outside `within_view` and the page's package | the build fails |

## Limits

- `rdeps` and `--show-target-hash` miss what was found. A tool that works out what a
  change affects must treat everything in `within_view` as a dependency, which
  selects too much but misses nothing.
- Validations of found targets do not run.
- `enforce_within_view_intersection()` in a `PACKAGE` file is not applied.
- A found target can be an input, but not a tool to run: the execution platform is
  chosen before the build.

[`question.md`][question] is what we might ask the maintainers.

## Try it

Building buck2 needs [rustup], and some patience: see [`patched-buck2`][patched].

```sh
git clone --depth 1 --branch 2026-12-15 https://github.com/facebook/buck2 trash/buck2
git -C trash/buck2 apply "$PWD"/poc/found-deps/dynattrs-dep.patch
(cd trash/buck2 && CARGO_PROFILE_DEV_DEBUG=0 cargo build --bin buck2)
export PATCHED_BUCK2="$PWD/trash/buck2/target/debug/buck2"
mise exec -- uv run pytest poc/found-deps/guide_test.py
```

Without `PATCHED_BUCK2`, the tests are skipped.

[bxl-deps]: ../bxl-deps/README.md
[page]: workspace/page.bzl
[patch]: dynattrs-dep.patch
[patched]: ../patched-buck2/README.md
[question]: question.md
[rustup]: https://rustup.rs/
[upstream]: ../../docs/dev/upstream.md
