"""Pages that include the outputs of other targets.

    page(
        name = "guide.md",
        src = "guide.md.in",
        may_include = ["//ship:deploy.txt", "//ship:rollback.txt"],
    )

Each `{{include TARGET}}` line becomes the content of that target's output. Of
the targets in may_include, only those the page does include are built.
"""

def _render_impl(actions, src, wanted, choices, render, out):
    names = wanted.read_string().splitlines()
    for name in names:
        if name not in choices:
            fail("{} is included, but is not in may_include".format(name))
    actions.run(
        [render, out, src, [choices[name] for name in names]],
        category = "render",
    )
    return []

_render = dynamic_actions(
    impl = _render_impl,
    attrs = {
        "choices": dynattrs.value(dict[str, typing.Any]),
        "out": dynattrs.output(),
        "render": dynattrs.value(typing.Any),
        "src": dynattrs.value(typing.Any),
        # Read before the impl runs, so that it can choose the render's inputs.
        "wanted": dynattrs.artifact_value(),
    },
)

def _page_impl(ctx):
    wanted = ctx.actions.declare_output("wanted")
    ctx.actions.run([ctx.attrs._scan, wanted.as_output(), ctx.attrs.src], category = "scan")
    out = ctx.actions.declare_output(ctx.label.name)
    ctx.actions.dynamic_output_new(_render(
        choices = {
            "//{}:{}".format(dep.label.package, dep.label.name): dep[DefaultInfo].default_outputs[0]
            for dep in ctx.attrs.may_include
        },
        out = out.as_output(),
        render = ctx.attrs._render,
        src = ctx.attrs.src,
        wanted = wanted,
    ))
    return [DefaultInfo(default_output = out)]

page = rule(
    impl = _page_impl,
    attrs = {
        "may_include": attrs.list(attrs.dep(), default = []),
        "src": attrs.source(),
        "_render": attrs.source(default = "//:bin/render"),
        "_scan": attrs.source(default = "//:bin/scan"),
    },
)
