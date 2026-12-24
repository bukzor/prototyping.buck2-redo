# Building a dependency from inside an action

A [redo] script can ask for a dependency when it finds that it needs one:
`redo-ifchange` builds it, waits, and records it for next time. Can a buck2
action do the same?

**Partly.** An action can build a target it never declared, and use the result.
But buck2 does not learn of the dependency, so later changes to it are missed.

## The story

A user guide includes the `--help` output of `ship`, the tool it documents:

```
guide/guide.md.in  ->  guide.md
  {{include //ship:deploy.txt}}  ->  the output of `ship deploy --help`
```

Whoever writes the guide adds an include and expects it to work, without
editing a `BUCK` file. So [`guide/render`][render] runs `buck2 build` for each
include on reaching it.

## Try it

```sh
mise exec -- uv run pytest poc/blocking-deps/guide_test.py
```

By hand:

```sh
cd poc/blocking-deps/workspace
cat "$(bin/buck2 build //guide:guide.md --show-full-simple-output)"
$EDITOR ship/ship       # change the help text
cat "$(bin/buck2 build //guide:guide.md --show-full-simple-output)"   # stale
```

## What works

- The nested build uses the outer build's daemon, so work is shared: a target
  built for an include is not built again for anyone else.

## Limits

- **The guide goes stale** when an included text changes.
- **A nested build needs the same config as the outer one.** buck2 refuses it
  otherwise. A wrapper that passes the current time, as in
  [`external-deps`][external-deps], would have to pass the outer build's time.

[redo]: https://redo.readthedocs.io/
[render]: workspace/guide/render
[external-deps]: ../external-deps/README.md
