"""The redo scripts of a package, `default.do` included, as one target.

    redo(
        name = "redo",
        srcs = glob(["**"], exclude = ["BUCK"]),
        goals = ["guide.md"],
    )

- `:redo[guide.md]` is the output of `guide.md.do`, or of the default script for it.
- `:redo[all]` is a directory of the goals, and of all that was made on the way.
- `redo.bxl` can use the target too, and needs no goals.

The goals are built in rounds. Each round attempts every script that has what it asked
for. When the last of them ends, the next round makes what they asked for that is new.
"""

load(":attempt.bzl", "RedoInfo", "attempt", "find_script", "join", "ready")

# Each round is a dynamic action made by the one before. By about 120, the name of a
# directory under buck-out is too long.
MAX_ROUNDS = 100

FoundInfo = provider(
    doc = "What is made so far, by path from the project root, and how to learn the rest.",
    fields = {
        "files": provider_field(dict[str, Artifact]),
        "next": provider_field(DynamicValue | None),  # resolves to another FoundInfo
    },
)

def _start_round(actions, n, info, needs, made, goals, all):
    """`needs`: for each unfinished path, what it asked for. `goals`: outputs not yet bound."""
    have = info.built | made
    attempts = {
        path: attempt(actions, info, path, {dep: have[dep] for dep in needs[path]})
        for path in ready(needs, have)
    }
    return actions.dynamic_output_new(_end_round(
        all = all,
        asked = {path: it.asked for path, it in attempts.items()},
        drafts = {path: it.draft for path, it in attempts.items()},
        goals = goals,
        info = info,
        made = made,
        n = n,
        needs = needs,
    ))

def _end_round_impl(actions, all, asked, drafts, goals, info, made, n, needs):
    goals = dict(goals)
    made = dict(made)
    needs = dict(needs)
    for path, file in asked.items():
        new = file.read_string().splitlines()
        if not new:
            made[path] = drafts[path]
            needs.pop(path)
            if path in goals:
                actions.copy_file(goals.pop(path), drafts[path])
            continue
        needs[path] = needs[path] + new
        for dep in new:
            if dep in info.built or dep in made or dep in needs:
                continue
            if not find_script(info.scripts, dep):
                fail("{} asks for {}, which is not in deps, and no script makes it".format(path, dep))
            needs[dep] = []
    if not needs:
        actions.copied_dir(all, made)
        return [FoundInfo(files = made, next = None)]
    if n == MAX_ROUNDS:
        fail("still asking after {} rounds: {}".format(n, ", ".join(needs)))
    return [FoundInfo(files = made, next = _start_round(actions, n + 1, info, needs, made, goals, all))]

_end_round = dynamic_actions(
    impl = _end_round_impl,
    attrs = {
        "all": dynattrs.output(),
        # Read before the impl runs, so it waits for every script of the round.
        "asked": dynattrs.dict(str, dynattrs.artifact_value()),
        "drafts": dynattrs.value(dict[str, Artifact]),
        "goals": dynattrs.dict(str, dynattrs.output()),
        "info": dynattrs.value(typing.Any),
        "made": dynattrs.value(dict[str, Artifact]),
        "n": dynattrs.value(int),
        "needs": dynattrs.value(dict[str, list[str]]),
    },
)

def _askable(ctx):
    """What the scripts may ask for."""
    built = {}
    scripts = {}
    sources = {}
    for src in ctx.attrs.srcs:
        path = join(ctx.label.package, src.short_path)
        if "\t" in path or "\n" in path:
            fail("a tab or a newline is in the name of {}".format(repr(path)))

        # buck2 strips each line of `used`, and ignores a line that names no source. So a
        # change to a source named "x " would be missed. Treat it as built.
        files = sources if src.is_source and path == path.strip() else built
        files[path] = src
        if path.endswith(".do"):
            scripts[path] = src
    for dep in ctx.attrs.deps:
        outputs = dep[DefaultInfo].default_outputs
        if len(outputs) != 1:
            fail("{} has {} outputs, not one".format(dep.label, len(outputs)))
        name = dep.label.sub_target[-1] if dep.label.sub_target else dep.label.name
        built[join(dep.label.package, name)] = outputs[0]
    targets = [
        do.removesuffix(".do")
        for do in scripts
        if not do.rpartition("/")[2].startswith("default.")
    ]

    # A line for each file: its path, then for a source, where it is.
    names = ctx.actions.write("names", [
        cmd_args(path, file, delimiter = "\t")
        for path, file in sources.items()
    ] + built.keys() + [path for path in targets if path not in sources and path not in built] + [""])
    return RedoInfo(
        built = built,
        names = names,
        scripts = scripts,
        sources = sources,
        tools = struct(attempt = ctx.attrs._attempt, redo_ifchange = ctx.attrs._redo_ifchange),
    )

def _redo_impl(ctx):
    info = _askable(ctx)
    if not ctx.attrs.goals:
        return [DefaultInfo(), info]
    paths = {goal: join(ctx.label.package, goal) for goal in ctx.attrs.goals}
    for path in paths.values():
        if not find_script(info.scripts, path):
            fail("no script makes the goal {}".format(path))
    outs = {goal: ctx.actions.declare_output("out", goal) for goal in paths}
    all = ctx.actions.declare_output("all", dir = True)
    first = _start_round(
        ctx.actions,
        1,
        info,
        {path: [] for path in paths.values()},
        {},
        {paths[goal]: out.as_output() for goal, out in outs.items()},
        all.as_output(),
    )
    return [
        DefaultInfo(
            default_outputs = outs.values(),
            sub_targets = {
                name: [DefaultInfo(default_output = out)]
                for name, out in (outs | {"all": all}).items()
            },
        ),
        FoundInfo(files = {}, next = first),
        info,
    ]

redo = rule(
    impl = _redo_impl,
    attrs = {
        "deps": attrs.list(attrs.dep(), default = []),
        "goals": attrs.list(attrs.string(), default = []),
        "srcs": attrs.list(attrs.source()),
        "_attempt": attrs.source(default = "//:bin/attempt"),
        "_redo_ifchange": attrs.source(default = "//:bin/redo-ifchange"),
    },
)

def _pick_impl(ctx):
    path = join(ctx.attrs.redo.label.package, ctx.attrs.output)
    out = ctx.actions.declare_output("out", ctx.attrs.output)
    _look(ctx.actions, ctx.attrs.redo[FoundInfo].next, path, out.as_output())
    return [DefaultInfo(default_output = out)]

def _look(actions, found, path, out):
    actions.dynamic_output_new(_copy_or_look_on(found = found, out = out, path = path))

def _copy_or_look_on_impl(actions, found, out, path):
    info = found.providers[FoundInfo]
    if path in info.files:
        actions.copy_file(out, info.files[path])
    elif info.next:
        _look(actions, info.next, path, out)
    else:
        fail("no script asked for {}, only for {}".format(path, ", ".join(info.files)))
    return []

_copy_or_look_on = dynamic_actions(
    impl = _copy_or_look_on_impl,
    attrs = {
        "found": dynattrs.dynamic_value(),
        "out": dynattrs.output(),
        "path": dynattrs.value(str),
    },
)

# One output that a redo() makes on the way to its goals, as a target of its own.
pick = rule(
    impl = _pick_impl,
    attrs = {
        "output": attrs.string(),
        "redo": attrs.dep(providers = [FoundInfo]),
    },
)
