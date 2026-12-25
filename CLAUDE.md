# buck2 POCs

- `poc/*/` -- one question about buck2 each: README, tests, and a buck2 project
  in `workspace/`. Build with its `bin/buck2`, not plain `buck2`.
- `project.py` -- shared test harness. Test with `mise exec -- uv run pytest`,
  from here.
- `docs/dev/` -- the detail. `ls` it before designing or adding a POC.
- `docs/dev/upstream.kb/` -- candidate changes to buck2 itself. Read
  `docs/dev/upstream.md` before working on one, or posting anything about one.
- `upstream-replies` -- bukzor's watcher for the buck2 threads we posted to
  (`status: sent` in `upstream.kb/`). It nags in bukzor's shell, not here: at the
  start of upstream work, read those threads with `gh api`. Never run it plain,
  which marks every thread as read. `upstream-replies add URL` after posting.
- `trash/` -- gitignored scratch. Move anything worth keeping into `docs/dev/`.
