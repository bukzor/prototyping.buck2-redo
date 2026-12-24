# buck2 proofs of concept

Each directory under `poc/` answers one question about buck2, with its own
README, tests and buck2 project.

- [`external-deps`][external-deps]: can a rule depend on something outside the
  project, and rerun only when it changes? Yes.
- [`blocking-deps`][blocking-deps]: can an action find and build its
  dependencies while it runs, as in redo? Yes, but some cycles hang.
- [`dynamic-deps`][dynamic-deps]: can a rule choose its dependencies by reading
  a file, with buck2's own features? Yes, from a list of candidates.
- [`recorded-deps`][recorded-deps]: can what a script used last time become its
  declared dependencies? Yes, but deleting one of them breaks the build.

Run every POC's tests, with Linux and [mise]:

```sh
mise install
mise exec -- uv run pytest
```

[external-deps]: poc/external-deps/README.md
[blocking-deps]: poc/blocking-deps/README.md
[dynamic-deps]: poc/dynamic-deps/README.md
[recorded-deps]: poc/recorded-deps/README.md
[mise]: https://mise.jdx.dev/
