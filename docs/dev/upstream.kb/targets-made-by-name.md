---
status: idea
---

# Let a package make a target when it is asked for by name

`buck2 build //lib:util.o` fails unless a `BUCK` file declares `util.o`, even if
`default.o.do` could make it. A `BUCK` file could instead give buck2 a function to call
with a name that it does not know. The function declares the target, or declines.

This is not [#710][710], which wanted targets from build output. The answer would depend
only on the name and on source files, so targets are still fixed before anything is built.

- **What queries lose:** `//lib:...` could not list these targets, as the names have no
  end. `rdeps` would find the ones that something mentions.
- **Where:** most lookups go through `get_target` in
  `app/buck2_node/src/nodes/eval_result.rs`. It reads a finished package, so making a target
  there means running Starlark again, later than buck2 does now. Not estimated.
- **Without it:** `buck2 bxl` can take a path, as in [default-scripts][default-scripts].

[710]: https://github.com/meta/buck2/issues/710
[default-scripts]: ../../../poc/default-scripts/README.md
