"""Pages that include the outputs of other targets.

    page(
        name = "guide.md",
        src = "guide.md.in",
        within_view = ["//ship/..."],
    )

Each `{{include TARGET}}` line becomes the content of that target's output, which
may have includes of its own. The page need not say which targets it includes,
only where they may be.
"""

def _expand(actions, name, src, out, seen, scripts):
    """Render src to out. Outputs along the way are named under `name`."""
    wanted = actions.declare_output(name, "wanted")
    actions.run(
        [scripts.scan, wanted.as_output(), src],
        category = "scan",
        identifier = name,
    )
    actions.dynamic_output_new(_find(
        name = name,
        out = out,
        scripts = scripts,
        seen = seen,
        src = src,
        wanted = wanted,
    ))

def _find_impl(actions, name, out, scripts, seen, src, wanted):
    labels = wanted.read_string().splitlines()
    for label in labels:
        if label in seen:
            fail("include cycle: " + " -> ".join(seen + [label]))
    actions.dynamic_output_new(_render(
        includes = labels,
        name = name,
        out = out,
        scripts = scripts,
        seen = seen,
        src = src,
    ))
    return []

_find = dynamic_actions(
    impl = _find_impl,
    attrs = {
        "name": dynattrs.value(str),
        "out": dynattrs.output(),
        "scripts": dynattrs.value(typing.Any),
        "seen": dynattrs.value(list[str]),
        "src": dynattrs.value(Artifact),
        # Read before the impl runs, so that it can look up what the page includes.
        "wanted": dynattrs.artifact_value(),
    },
)

def _render_impl(actions, includes, name, out, scripts, seen, src):
    files = []
    for i, dep in enumerate(includes):
        file = actions.declare_output(name, "{}.txt".format(i))
        label = "//{}:{}".format(dep.label.package, dep.label.name)
        page = dep[DefaultInfo].default_outputs[0]
        _expand(actions, "{}/{}".format(name, i), page, file.as_output(), seen + [label], scripts)
        files.append(file)
    actions.run([scripts.render, out, src, files], category = "render", identifier = name)
    return []

_render = dynamic_actions(
    impl = _render_impl,
    attrs = {
        # Takes labels, and gives the impl their providers.
        "includes": dynattrs.list(dynattrs.dep()),
        "name": dynattrs.value(str),
        "out": dynattrs.output(),
        "scripts": dynattrs.value(typing.Any),
        "seen": dynattrs.value(list[str]),
        "src": dynattrs.value(Artifact),
    },
)

def _page_impl(ctx):
    out = ctx.actions.declare_output(ctx.label.name)
    scripts = struct(render = ctx.attrs._render, scan = ctx.attrs._scan)
    _expand(ctx.actions, "page", ctx.attrs.src, out.as_output(), [], scripts)
    return [DefaultInfo(default_output = out)]

page = rule(
    impl = _page_impl,
    attrs = {
        "src": attrs.source(),
        "_render": attrs.source(default = "//:bin/render"),
        "_scan": attrs.source(default = "//:bin/scan"),
    },
)
