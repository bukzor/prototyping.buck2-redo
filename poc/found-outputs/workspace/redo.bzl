"""redo, with `default.do`, on a buck2 where dynamic actions may create anonymous targets.

    redo_files(name = "files", srcs = glob(["**"], exclude = ["BUCK"]), deps = ["//lib:files"])
    redo(name = "app", files = ":files")

Every redo target, such as `lib/foo.o`, is an anonymous target. What makes it unique is its
path, and the `redo_files()` that holds its script. So all who ask for it share it, and
nobody has to list it.
"""

RedoFiles = provider(fields = {
    # What a script may ask for, besides redo targets, by path from the project root.
    "built": provider_field(dict[str, Artifact]),
    "names": provider_field(Artifact),
    # Other packages, whose scripts can also make what a script asks for.
    "others": provider_field(dict[str, Dependency]),
    "package": provider_field(str),
    "programs": provider_field(dict[str, Artifact]),
    "sources": provider_field(dict[str, Artifact]),
})

RedoOut = provider(fields = {"out": provider_field(Artifact)})

def _join(directory, name):
    return directory + "/" + name if directory else name

def _find_script(files, path):
    """Return the script that makes this path and the extension it matched, as redo does."""
    if path + ".do" in files.sources:
        return path + ".do", ""
    directory, _, name = path.rpartition("/")
    suffixes = []
    parts = name.split(".")
    for i in range(1, len(parts)):
        suffixes.append("." + ".".join(parts[i:]))
    suffixes.append("")
    for _ in range(path.count("/") + 1):
        for suffix in suffixes:
            script = _join(directory, "default{}.do".format(suffix))
            if script in files.sources:
                return script, suffix
        directory = directory.rpartition("/")[0]
    return None, None

def _redo_out(actions, files_dep, path):
    target = actions.anon_target(_redo_target, {"files": files_dep, "name": "redo//:" + path, "path": path})
    return actions.assert_has_content_based_path(target.artifact("out"))

def _make(actions, files_dep, path, asker):
    """Return the output of the redo target at this path, whichever package it is in."""
    files = files_dep[RedoFiles]
    if path in files.built:
        return files.built[path]
    owner = None
    for package, dep in files.others.items() + [(files.package, files_dep)]:
        if (not package or path.startswith(package + "/")) and (owner == None or len(package) > len(owner[0])):
            owner = (package, dep)
    if owner == None:
        fail("{} asks for {}, which is not in its package, nor in deps".format(asker, path))
    files = owner[1][RedoFiles]
    if path in files.sources:
        return files.sources[path]
    if path in files.built:
        return files.built[path]
    if not _find_script(files, path)[0]:
        fail("{} asks for {}, which no script makes".format(asker, path))
    return _redo_out(actions, owner[1], path)

def _attempt(actions, files_dep, given, out, path):
    """Run the script with the built files it is given. Then finish, or attempt it again."""
    files = files_dep[RedoFiles]
    script, ext = _find_script(files, path)
    n = str(len(given))
    asked = actions.declare_output("asked", n)
    draft = actions.declare_output("draft", n)
    used = actions.declare_output("used", n)
    tag = actions.artifact_tag()
    actions.run(
        cmd_args(
            files.programs["attempt"],
            draft.as_output(),
            asked.as_output(),
            tag.tag_artifacts(used.as_output()),
            files.names,
            files.programs["redo-ifchange"],
            files.sources[script],
            script,
            path,
            ext,
            [[p, f] for p, f in given.items()],
            hidden = tag.tag_artifacts(cmd_args(files.sources.values())),
        ),
        category = "redo",
        dep_files = {"sources": tag},
        identifier = "{} given {}".format(path, n),
    )
    actions.dynamic_output_new(_finish_or_retry(
        asked = asked,
        draft = draft,
        files_dep = files_dep,
        given = given,
        out = out,
        path = path,
    ))

def _finish_or_retry_impl(actions, asked, draft, files_dep, given, out, path):
    wanted = asked.read_string().splitlines()
    if wanted:
        given = given | {p: _make(actions, files_dep, p, path) for p in wanted}
        _attempt(actions, files_dep, given, out, path)
    else:
        actions.copy_file(out, draft)
    return []

_finish_or_retry = dynamic_actions(
    impl = _finish_or_retry_impl,
    attrs = {
        "asked": dynattrs.artifact_value(),
        "draft": dynattrs.value(Artifact),
        "files_dep": dynattrs.value(Dependency),
        "given": dynattrs.value(typing.Any),
        "out": dynattrs.output(),
        "path": dynattrs.value(str),
    },
)

def _redo_target_impl(ctx):
    out = ctx.actions.declare_output("out", ctx.attrs.path)
    _attempt(ctx.actions, ctx.attrs.files, {}, out.as_output(), ctx.attrs.path)
    return [DefaultInfo(default_output = out), RedoOut(out = out)]

_redo_target = anon_rule(
    impl = _redo_target_impl,
    attrs = {
        "files": attrs.dep(providers = [RedoFiles]),
        "path": attrs.string(),
    },
    artifact_promise_mappings = {"out": lambda providers: providers[RedoOut].out},
)

def _redo_files_impl(ctx):
    package = ctx.label.package
    sources = {}
    built = {}
    for src in ctx.attrs.srcs:
        (sources if src.is_source else built)[_join(package, src.short_path)] = src
    others = {}
    for dep in ctx.attrs.deps:
        if RedoFiles in dep:
            others[dep.label.package] = dep
        else:
            built[_join(dep.label.package, dep.label.name)] = dep[DefaultInfo].default_outputs[0]
    names = ctx.actions.write("names", [
        cmd_args(path, file, delimiter = "\t")
        for path, file in sources.items()
    ] + built.keys() + [""])
    return [
        DefaultInfo(),
        RedoFiles(
            built = built,
            names = names,
            others = others,
            package = package,
            programs = {"attempt": ctx.attrs._attempt, "redo-ifchange": ctx.attrs._redo_ifchange},
            sources = sources,
        ),
    ]

redo_files = rule(
    impl = _redo_files_impl,
    attrs = {
        "deps": attrs.list(attrs.dep(), default = []),
        "srcs": attrs.list(attrs.source()),
        "_attempt": attrs.source(default = "//:bin/attempt"),
        "_redo_ifchange": attrs.source(default = "//:bin/redo-ifchange"),
    },
)

def _redo_impl(ctx):
    path = _join(ctx.label.package, ctx.label.name)
    return [DefaultInfo(default_output = _redo_out(ctx.actions, ctx.attrs.files, path))]

redo = rule(
    impl = _redo_impl,
    attrs = {"files": attrs.dep(providers = [RedoFiles])},
)
