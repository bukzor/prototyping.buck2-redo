"""Every page in a package, as one target. No page is listed.

    pages(
        name = "pages",
        srcs = glob(["**/*.in"]),
        deps = ["//ship:deploy.txt", "//ship:pages"],
    )

Here `guide.md.in` makes `:pages[guide.md]`. Each `{{include PAGE}}` line in it becomes
the content of another page in the package, or of an output of one of the deps:

    {{include intro.md}}
    {{include //ship:deploy.txt}}
    {{include //ship:pages[support.md]}}

Only what a page does include is built for it.
"""

def _render_impl(actions, choices, name, out, render, src, wanted):
    includes = wanted.read_string().splitlines()
    for include in includes:
        if include not in choices:
            fail("{} includes {}, which is not a page here, nor in deps".format(name, include))
    actions.run(
        [render, out, src, [choices[include] for include in includes]],
        category = "render",
        identifier = name,
    )
    return []

_render = dynamic_actions(
    impl = _render_impl,
    attrs = {
        "choices": dynattrs.value(dict[str, Artifact]),
        "name": dynattrs.value(str),
        "out": dynattrs.output(),
        "render": dynattrs.value(Artifact),
        "src": dynattrs.value(Artifact),
        # Read before the impl runs, so that it can choose the render's inputs.
        "wanted": dynattrs.artifact_value(),
    },
)

def _outputs(dep):
    """The outputs of a target, by the label that names each one."""
    label = "//{}:{}".format(dep.label.package, dep.label.name)
    infos = {label: dep[DefaultInfo]}
    for name, providers in dep[DefaultInfo].sub_targets.items():
        infos["{}[{}]".format(label, name)] = providers[DefaultInfo]
    return {
        label: info.default_outputs[0]
        for label, info in infos.items()
        if len(info.default_outputs) == 1
    }

def _pages_impl(ctx):
    srcs = {src.short_path.removesuffix(".in"): src for src in ctx.attrs.srcs}
    outs = {name: ctx.actions.declare_output("out", name) for name in srcs}
    choices = dict(outs)
    for dep in ctx.attrs.deps:
        choices.update(_outputs(dep))
    for name, src in srcs.items():
        wanted = ctx.actions.declare_output("wanted", name)
        ctx.actions.run(
            [ctx.attrs._scan, wanted.as_output(), src],
            category = "scan",
            identifier = name,
        )
        ctx.actions.dynamic_output_new(_render(
            choices = choices,
            name = name,
            out = outs[name].as_output(),
            render = ctx.attrs._render,
            src = src,
            wanted = wanted,
        ))
    return [DefaultInfo(
        default_outputs = outs.values(),
        sub_targets = {name: [DefaultInfo(default_output = out)] for name, out in outs.items()},
    )]

pages = rule(
    impl = _pages_impl,
    attrs = {
        "deps": attrs.list(attrs.dep(), default = []),
        "srcs": attrs.list(attrs.source()),
        "_render": attrs.source(default = "//:bin/render"),
        "_scan": attrs.source(default = "//:bin/scan"),
    },
)
