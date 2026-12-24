# buck2 proofs of concept

Each directory under `poc/` answers one question about buck2, with its own
README, tests and buck2 project.

- [`external-deps`][external-deps]: can a rule depend on something outside the
  project, and rerun only when it changes? Yes.
- [`blocking-deps`][blocking-deps]: can an action build a dependency that it
  discovers while running? Yes, but the result goes stale.

Run every POC's tests, with Linux and [mise]:

```sh
mise install
mise exec -- uv run pytest
```

[external-deps]: poc/external-deps/README.md
[blocking-deps]: poc/blocking-deps/README.md
[mise]: https://mise.jdx.dev/
