# Finding dependencies with a BXL script

A buck2 action must declare its inputs before it starts, so a rule can only
choose them [from a list][dynamic-deps]. [BXL][bxl] scripts can look up any
target by name. Can one build whatever a page turns out to include?

**Yes, with nothing listed in a `BUCK` file.** buck2 knows the real
dependencies, runs nothing when nothing has changed, and reports cycles. The
catch: **the page is not a target**. You build it with `buck2 bxl`, and no
target can depend on it.

## The story

A user guide includes the `--help` output of `ship`, the tool it documents:

```
guide/guide.md.in  ->  page.md
  {{include //ship:deploy.txt}}  ->  the output of `ship deploy --help`
```

Whoever writes the guide adds an include and expects it to work, without
editing a `BUCK` file. An included text may have includes of its own.

## Try it

```sh
mise exec -- uv run pytest poc/bxl-deps/guide_test.py
```

By hand:

```sh
cd poc/bxl-deps/workspace
cat "$(bin/buck2 bxl //page.bxl:main -- --page guide/guide.md.in)"
$EDITOR ship/ship guide/guide.md.in   # change the help text, or the includes
cat "$(bin/buck2 bxl //page.bxl:main -- --page guide/guide.md.in)"
```

## How it works

[`page.bxl`][page] splits the work where a redo script would wait:

1. An action scans the page, and writes the list of its includes.
2. buck2 reads that list and calls a function made with
   [`bxl.dynamic_actions`][dynamic]. It looks up each target with
   `configured_targets()`, and gets its output from `analysis()`.
3. Each included text may be a page too, so it goes through the same steps.
4. An action renders the page. The included texts are its inputs, so buck2
   builds them first.

The function is told which includes led to it, and fails if one comes round
again.

## Using the page in an ordinary target

buck2 rules this out directly. A `.bzl` or `BUCK` file may not load a `.bxl`
file. An ordinary rule can call `bxl.dynamic_actions`, but its function is not
given the BXL context that looks up targets.

Two ways around it work:

- **Pass the page as config.** Run the script, then `buck2 build` with its path
  and a hash of its content as `-c` options. A target that uses both reruns only
  when the page changes. [The test][test] shows this with a `genrule`. Something
  must run the two commands in order, and buck2 does not know that the target
  depends on the page.
- **Stay inside BXL.** The script can hand the page to an ordinary rule as an
  [anon target][anon], but the result is again not a target.

A `genrule` that runs `buck2 bxl` itself goes stale: it does not rerun when an
included text changes.

## Limits

- **`buck2 build` and queries cannot see the page**, as it is not a target.
- **`visibility` is not checked**, so a page can include a target that is private
  to its package.
- **A target included in two places is rendered twice**, though built once.
- **A new daemon reruns everything.**

Saving a file during the build is safe, unlike in `blocking-deps`.

## Compared with the others

| | here | [`dynamic-deps`][dynamic-deps] | [`blocking-deps`][blocking-deps] | [`recorded-deps`][recorded-deps] |
|---|---|---|---|---|
| New include | just works | must be in `may_include` | just works | just works |
| The page is a target | no | yes | yes | yes |
| Nothing changed | runs nothing | runs nothing | checks every rule | runs nothing |
| Cycle | reported | reported | some hang | some hang |
| Deleting a target no longer included | fine | must leave `may_include` too | fine | breaks the build |

An unchanged build took about 0.19 s with 0, 1 or 10 includes. `dynamic-deps`
took the same, measured alongside on a busy machine.

Choose this one when the page is an end product that people or CI ask for by
name. If other targets need it, choose `dynamic-deps`.

[anon]: https://buck2.build/docs/rule_authors/anon_targets/
[blocking-deps]: ../blocking-deps/README.md
[bxl]: https://buck2.build/docs/bxl/
[dynamic-deps]: ../dynamic-deps/README.md
[dynamic]: https://buck2.build/docs/bxl/how_tos/how_to_run_actions_based_on_the_content_of_artifact/
[page]: workspace/page.bxl
[recorded-deps]: ../recorded-deps/README.md
[test]: guide_test.py
