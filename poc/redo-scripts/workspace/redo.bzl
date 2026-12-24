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

A script starts with none of them. When it asks for some, it stops, and buck2 builds
them. Then it runs again from the start, with everything it has asked for so far.
"""

# files: what a script may ask for, by path from the project root.
RedoInfo = provider(fields = {"files": provider_field(dict[str, Artifact])})

def _attempt(actions, job, given, out):
    """Run the script with the files it is given. Then finish, or attempt it again."""
    n = len(given)
    asked = actions.declare_output("asked/{}".format(n), job.name)
    draft = actions.declare_output("draft/{}".format(n), job.name)
    actions.run(
        [
            job.attempt,
            draft.as_output(),
            asked.as_output(),
            job.redo_ifchange,
            job.script,
            job.target,
            [[path, job.files[path]] for path in given],
        ],
        category = "redo",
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
        if path not in job.files:
            fail("{}.do asks for {}, which is not in its package, nor in deps".format(job.target, path))
    if paths:
        _attempt(actions, job, given + paths, out)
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

def _files_of(dep):
    if RedoInfo in dep:
        return dep[RedoInfo].files
    name = dep.label.sub_target[-1] if dep.label.sub_target else dep.label.name
    return {_join(dep.label.package, name): dep[DefaultInfo].default_outputs[0]}

def _add(files, more):
    for path, file in more.items():
        if path in files:
            fail("two files would be at {}".format(path))
        files[path] = file

def _redo_impl(ctx):
    package = ctx.label.package
    scripts = {}
    own = {}
    for src in ctx.attrs.srcs:
        _add(own, {_join(package, src.short_path): src})
        if src.short_path.endswith(".do"):
            if src.basename.startswith("default."):
                fail("{}: default scripts are not supported".format(src.short_path))
            scripts[src.short_path.removesuffix(".do")] = src
    outs = {name: ctx.actions.declare_output("out", name) for name in scripts}
    _add(own, {_join(package, name): out for name, out in outs.items()})

    files = dict(own)
    for dep in ctx.attrs.deps:
        _add(files, _files_of(dep))
    for name, script in scripts.items():
        job = struct(
            attempt = ctx.attrs._attempt,
            files = files,
            name = name,
            redo_ifchange = ctx.attrs._redo_ifchange,
            script = script,
            target = _join(package, name),
        )
        _attempt(ctx.actions, job, [], outs[name].as_output())
    return [
        DefaultInfo(
            default_outputs = outs.values(),
            sub_targets = {name: [DefaultInfo(default_output = out)] for name, out in outs.items()},
        ),
        RedoInfo(files = own),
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
