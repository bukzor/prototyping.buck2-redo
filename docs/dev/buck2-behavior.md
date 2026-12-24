# buck2 behavior

Observed with the version pinned in `mise.toml`, 2026-12-15. How buck2 treats
files outside the project is in the [external-deps README][external-deps].

## Rebuilding

- An action reruns only when its declared inputs change. There is no
  `redo-always`.
- An action whose output comes out the same stops the rebuild there.
- Changing a `-c` value does not restart the daemon.
- A new daemon reruns everything.

## Nested builds

An action can run `buck2 build`, and shares the outer build's daemon. If the
inner config differs, buck2 refuses: "Recursive invocation of Buck, with a
different state".

## Writing genrules

- They run in a directory under `buck-out`. Set `repo_relative_root = True` to
  run from the project root, as `../` paths need.
- `$(cat $(location :x))` does not parse. Pass `$(location :x)` to a command as
  an argument instead.
- `: $(location :x);` declares a dependency without reading it.
- A dependency in another package needs `visibility`.

## Config

- `-c KEY=VALUE` and `<file:...>` includes split at the first `=`, so a path
  containing `=` breaks them. This is why the tests avoid `$TMPDIR`.
- An include whose path starts with `../` is refused. An absolute one works.

## Seeing what ran

`buck2 log what-ran` can lag the build by a moment. For an exact answer, build
with `--event-log PATH`, then run `buck2 log what-ran PATH`.

[external-deps]: ../../poc/external-deps/README.md
