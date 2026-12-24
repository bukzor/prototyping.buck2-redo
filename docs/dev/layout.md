# Layout

```
mise.toml pyproject.toml uv.lock   pinned tools, and pytest settings
project.py                         test harness, shared by the POCs
poc/<name>/
  README.md                        the question, the answer, how to try it
  *_test.py
  workspace/                       a buck2 project: .buckroot, .buckconfig, ...
    bin/buck2                      wrapper that the harness runs
  out-of-tree/                     optional: files outside that project
```

## One buck2 project per POC

A single project at the top of the repo would contain `out-of-tree/`, and so
could not show what happens to files outside a project. Separate projects also
have separate daemons and config.

A POC that needs another's code, such as its wrapper or a `.bzl` file, copies it.

> [!@bukzor] 2026-12-23, sensatim: leave shared bits copied, unless they're
> guaranteed to be used by all future POCs.

## Adding a POC

1. Create `poc/<name>/` as above. pytest finds `poc/*/*_test.py`.
2. In tests, `copy_project(Path(__file__).parent, tmp_path)` gives a disposable
   copy with its own daemon. `Project.build` returns the labels of the rules
   that ran.
3. Add it to the list in the top README.
