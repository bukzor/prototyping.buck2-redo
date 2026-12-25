# Draft question for the maintainers

Not posted. For a new issue on meta/buck2, once bukzor has reviewed it.

## Title

Could a rule depend on targets it finds during the build, if `within_view` bounds them?

## Description

I'd like to know whether you would consider this before I propose any code.

**The problem.** My user guide includes the output of other targets, such as `{{include //ship:deploy.txt}}`. A BXL dynamic action handles this well. It reads the list of includes from a built file, looks the targets up with `analysis()`, and uses their outputs as inputs. But the guide is then not a target, so no other target can depend on it. In a rule, I have to list every target that the guide might include.

**The idea.** A new attribute kind for `dynamic_actions`, `dynattrs.dep()`, takes a label and gives the function a `Dependency`. The target gets the same configuration as one declared with `attrs.dep()`, and its `visibility` is checked. This does not create targets, and a target's providers still do not depend on its actions.

**The objection I expect.** Queries can't see such a dependency, and #710 explains why that matters for target determination. So the prototype requires a declared bound. The target must set `within_view`, and the build fails if it depends on anything outside that and its own package:

```python
page(
    name = "guide.md",
    src = "guide.md.in",
    within_view = ["//ship/..."],
)
```

`buck2 targets --output-attribute within_view` shows the bound without building anything. A target determinator could treat the guide as depending on all of `//ship/...` and `//guide:`. That selects too much, but misses nothing. buck2-change-detector already treats the patterns in `ci_deps` this way. Tools that aren't changed would still miss these dependencies: `rdeps` and `--show-target-hash --target-hash-recursive true` do not include them.

**Remote execution.** This should fit, because targets are looked up between actions, never inside one:

- Every action has its complete inputs before it starts. Its action digest changes with the content of what was found, and is the same again when that content is restored.
- The rule's actions keep the execution platform chosen before the build. The targets found are built in the rule's target configuration, and their own actions choose their own execution platforms. So they can be inputs, but not tools to run.
- The cost is that buck2 downloads the file that names the targets, as `dynattrs.artifact_value()` does today.

I have only run it locally, not against a remote backend.

**The prototype.** It is about 200 lines of Rust on 2026-12-15, written with Claude Code. In local tests:

- An unchanged build runs nothing, and a rebuild stops where an output is unchanged.
- Cycles are reported, including one through a `genrule`.
- A target that is deleted, not visible or incompatible is an error.

It has two known gaps. The validations of targets found this way don't run, and `enforce_within_view_intersection()` isn't applied.

**My questions:**

1. Is a declared bound enough to make this acceptable, or is any dependency that queries can't see ruled out?
2. If it could be enough, is `within_view` the right place for it? Would you also want it off by default, behind a buckconfig allowlist like the one in #1287?
3. If not, is there another way you would like a target to use what a BXL script builds?
