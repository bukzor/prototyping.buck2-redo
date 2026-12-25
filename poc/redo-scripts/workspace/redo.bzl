"""Every redo script in a package, as one target.

    redo(
        name = "redo",
        srcs = glob(["**"], exclude = ["BUCK"]),
        deps = ["//ship:deploy.txt", "//ship:redo"],
    )

Here `guide.md.do` makes `:redo[guide.md]`. A script may pass these to `redo-ifchange`,
by their paths from its own directory:

- `intro.md`: any file or target in the package
- `../ship/deploy.txt`: the output of `//ship:deploy.txt`, if it is one of the deps
- `../ship/commands.txt`: any file or target of another `redo()`, if it is one of the deps

A script can list all of these from the start, but cannot read one until it asks. If it
asks for a source, it gets it at once. If it asks for a built file, it stops, and buck2
builds the file. Then it runs again from the start, with all that it has asked for so far.
"""

# What a script may ask for, by path from the project root.
RedoInfo = provider(fields = {
    "built": provider_field(dict[str, Artifact]),
    "sources": provider_field(dict[str, Artifact]),
})

def _attempt(actions, job, given, out):
    """Run the script with the built files it is given. Then finish, or attempt it again."""
    n = len(given)
    asked = actions.declare_output("asked/{}".format(n), job.name)
    draft = actions.declare_output("draft/{}".format(n), job.name)
    used = actions.declare_output("used/{}".format(n), job.name)

    # After the first run, buck2 ignores a change to any source that is not in `used`.
    tag = actions.artifact_tag()
    actions.run(
        cmd_args(
            job.attempt,
            draft.as_output(),
            asked.as_output(),
            tag.tag_artifacts(used.as_output()),
            job.names,
            job.redo_ifchange,
            job.script,
            job.target,
            [[path, job.built[path]] for path in given],
            hidden = tag.tag_artifacts(cmd_args(job.sources)),
        ),
        category = "redo",
        dep_files = {"sources": tag},
        identifier = "{} given {}".format(job.name, n),
    )
    actions.dynamic_output_new(_finish_or_retry(
        asked = asked,
        draft = draft,
        given = given,
        job = job,
        out = out,
    ))

def _finish_or_retry_impl(actions, asked, draft, given, job, out):
    paths = asked.read_string().splitlines()
    for path in paths:
        if path not in job.built:
            fail("{}.do asks for {}, which is not in its package, nor in deps".format(job.target, path))
    if paths:
        _attempt(actions, job, given + {path: None for path in paths}.keys(), out)
    else:
        actions.copy_file(out, draft)
    return []

_finish_or_retry = dynamic_actions(
    impl = _finish_or_retry_impl,
    attrs = {
        # Read before the impl runs, so that it can choose the next attempt's inputs.
        "asked": dynattrs.artifact_value(),
        "draft": dynattrs.value(Artifact),
        "given": dynattrs.value(list[str]),
        "job": dynattrs.value(typing.Any),
        "out": dynattrs.output(),
    },
)

def _join(package, name):
    return package + "/" + name if package else name

def _askable(dep):
    if RedoInfo in dep:
        return dep[RedoInfo]
    name = dep.label.sub_target[-1] if dep.label.sub_target else dep.label.name
    path = _join(dep.label.package, name)
    return RedoInfo(built = {path: dep[DefaultInfo].default_outputs[0]}, sources = {})

def _merge(infos):
    built = {}
    sources = {}
    for info in infos:
        for files, more in [(built, info.built), (sources, info.sources)]:
            for path, file in more.items():
                if path in built or path in sources:
                    fail("two files would be at {}".format(path))
                files[path] = file
    return RedoInfo(built = built, sources = sources)

def _redo_impl(ctx):
    package = ctx.label.package
    scripts = {}
    built = {}
    sources = {}
    for src in ctx.attrs.srcs:
        path = _join(package, src.short_path)
        if "\t" in path or "\n" in path:
            fail("a tab or a newline is in the name of {}".format(repr(path)))

        # buck2 strips each line of `used`, and ignores a line that names no source. So a
        # change to a source named "x " would be missed. Treat it as built.
        files = sources if src.is_source and path == path.strip() else built
        files[path] = src
        if src.short_path.endswith(".do"):
            if src.basename.startswith("default."):
                fail("{}: default scripts are not supported".format(src.short_path))
            scripts[src.short_path.removesuffix(".do")] = src
    outs = {name: ctx.actions.declare_output("out", name) for name in scripts}
    own = _merge([
        RedoInfo(built = built, sources = sources),
        RedoInfo(built = {_join(package, name): out for name, out in outs.items()}, sources = {}),
    ])
    askable = _merge([own] + [_askable(dep) for dep in ctx.attrs.deps])

    # A line for each file: its path, then for a source, where it is.
    names = ctx.actions.write("names", [
        cmd_args(path, file, delimiter = "\t")
        for path, file in askable.sources.items()
    ] + askable.built.keys() + [""])
    for name, script in scripts.items():
        job = struct(
            attempt = ctx.attrs._attempt,
            built = askable.built,
            name = name,
            names = names,
            redo_ifchange = ctx.attrs._redo_ifchange,
            script = script,
            sources = askable.sources.values(),
            target = _join(package, name),
        )
        _attempt(ctx.actions, job, [], outs[name].as_output())
    return [
        DefaultInfo(
            default_outputs = outs.values(),
            sub_targets = {name: [DefaultInfo(default_output = out)] for name, out in outs.items()},
        ),
        own,
    ]

redo = rule(
    impl = _redo_impl,
    attrs = {
        "deps": attrs.list(attrs.dep(), default = []),
        "srcs": attrs.list(attrs.source()),
        "_attempt": attrs.source(default = "//:bin/attempt"),
        "_redo_ifchange": attrs.source(default = "//:bin/redo-ifchange"),
    },
)
