# buck2 POCs

- `poc/*/` -- one question about buck2 each: README, tests, and a buck2 project
  in `workspace/`. Build with its `bin/buck2`, not plain `buck2`.
- `project.py` -- shared test harness. Test with `mise exec -- uv run pytest`,
  from here.
- `docs/dev/` -- the detail. `ls` it before designing or adding a POC.
