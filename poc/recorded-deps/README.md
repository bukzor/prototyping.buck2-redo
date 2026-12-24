# Declaring what a script used last time

[`blocking-deps`][blocking-deps] lets a script build its dependencies as it
finds them, but buck2 never learns of them, so every rule checks its own on
every build. Can they become ordinary declared dependencies once found?

**Yes, from the next build on.** Then an unchanged build runs nothing, and
buck2's queries see the dependencies. The catch: **deleting a target that is
still on record breaks the build** until the records are deleted.

## The story

A user guide includes the `--help` output of `ship`, the tool it documents:

```
guide/guide.md.in  ->  guide.md
  {{include //ship:deploy.txt}}  ->  the output of `ship deploy --help`
```

## Try it

```sh
mise exec -- uv run pytest poc/recorded-deps/guide_test.py
```

By hand:

```sh
cd poc/recorded-deps/workspace
bin/buck2 build //guide:guide.md                  # finds //ship:deploy.txt
bin/buck2 uquery 'deps(//guide:guide.md, 1)'      # now a declared dependency
```

## How it works

1. The script runs as in `blocking-deps`. [`bin/redo`][redo-script] then writes
   what it used to `buck-out/redo-records`.
2. [`bin/buck2`][wrapper] passes those records to buck2 as config. It does not
   read them, so it knows no dependencies itself.
3. [`redo()`][rule] adds its own record to its declared inputs.

This is sound because a script's needs change only when something it read does,
and everything it read is declared.

Newly declaring a dependency reruns the action once more. `bin/redo` finds the
content unchanged, and skips the script.

| Build | Actions run |
|---|---|
| first | `render`, and the help text it includes |
| second | the check only |
| later, nothing changed | none |
| `ship` changed, same help text | the help text |
| help text changed | the help text, then `render` |

## Limits

- **A recorded target that is deleted or renamed breaks the build**, even if
  nothing needs it any more. Recover with `rm -r buck-out/redo-records`.
- **Builds must go through `bin/buck2`**, or dependencies found earlier go
  unnoticed.
- **Two builds at once can clash**, since each rewrites the config that nested
  builds must agree on.
- While a script runs, it has the limits of `blocking-deps`: some cycles hang,
  and saving a file in the project can fail the build. A build that runs no
  scripts is not affected.

[blocking-deps]: ../blocking-deps/README.md
[redo-script]: workspace/bin/redo
[rule]: workspace/redo.bzl
[wrapper]: workspace/bin/buck2
