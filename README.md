# buck2 proofs of concept

Each directory under `poc/` answers one question about buck2, with its own
README, buck2 project, and tests or a demo script.

- [`redo-scripts`][redo-scripts]: can buck2 run redo scripts, which ask for dependencies
  as they go? Yes, by running a script again each time it asks for a new built file.
- [`external-deps`][external-deps]: can a rule depend on something outside the
  project, and rerun only when it changes? Yes.
- [`blocking-deps`][blocking-deps]: can an action find and build its
  dependencies while it runs, as in redo? Yes, but some cycles hang.
- [`dynamic-deps`][dynamic-deps]: can a rule choose its dependencies by reading
  a file, with buck2's own features? Yes, from a list of candidates.
- [`recorded-deps`][recorded-deps]: can what a script used last time become its
  declared dependencies? Yes, but deleting one of them breaks the build.
- [`bxl-deps`][bxl-deps]: can a BXL script build whatever a page turns out to
  include? Yes, with nothing listed, but no target can depend on the page.
- [`implied-targets`][implied-targets]: can files imply targets, which find their own
  dependencies, as in redo? Yes, if packages do not depend on each other in a cycle.
- [`patched-buck2`][patched-buck2]: could a small patch let buck2 itself track
  what an action finds it needs? Yes, but not one to send upstream.
- [`found-deps`][found-deps]: could a patch let an ordinary rule depend on targets it
  finds during the build? Yes, if it declares where they may be.
- [`default-scripts`][default-scripts]: can stock buck2 run `default.do` scripts, whose
  outputs nobody declared? Yes, inside one target, or in a BXL script.
- [`found-outputs`][found-outputs]: could a target depend on an output that nobody
  declared, as `default.do` allows, and share it? Yes, with a small patch.
- [`host-facts`][host-facts]: can buck2 alone, with no wrapper, keep facts about
  the host current? Yes, with an action that rewrites its own input.

Run every POC's tests, with Linux and [mise]:

```sh
mise install
mise exec -- uv run pytest
```

[redo-scripts]: poc/redo-scripts/README.md
[external-deps]: poc/external-deps/README.md
[blocking-deps]: poc/blocking-deps/README.md
[dynamic-deps]: poc/dynamic-deps/README.md
[recorded-deps]: poc/recorded-deps/README.md
[bxl-deps]: poc/bxl-deps/README.md
[implied-targets]: poc/implied-targets/README.md
[patched-buck2]: poc/patched-buck2/README.md
[found-deps]: poc/found-deps/README.md
[default-scripts]: poc/default-scripts/README.md
[found-outputs]: poc/found-outputs/README.md
[host-facts]: poc/host-facts/README.md
[mise]: https://mise.jdx.dev/
