"""Rules whose dependencies are found while they run, as in redo.

    redo(
        name = "guide.md",
        script = "render",
        srcs = ["guide.md.in"],
    )

runs `render guide.md.in > guide.md` from the project root. The script may call
`bin/buck2-redo-ifchange TARGET...` at any point. That builds the targets,
prints their paths, and makes the rule depend on them.
"""

def _redo_impl(ctx):
    out = ctx.actions.declare_output(ctx.label.name)
    # The patched buck2 reads this once the script is done.
    discovered = ctx.actions.declare_output("discovered-targets")
    ctx.actions.run(
        cmd_args(
            "sh",
            "-c",
            'out=$1; export DISCOVERED_TARGETS=$2; shift 2; : > "$DISCOVERED_TARGETS"; "$@" > "$out"',
            "-",
            out.as_output(),
            discovered.as_output(),
            ctx.attrs.script,
            ctx.attrs.srcs,
            hidden = ctx.attrs._ifchange,
        ),
        category = "redo",
        local_only = True,
    )
    return [DefaultInfo(default_output = out)]

redo = rule(
    impl = _redo_impl,
    attrs = {
        "script": attrs.source(),
        "srcs": attrs.list(attrs.source(), default = []),
        "_ifchange": attrs.source(default = "//:bin/buck2-redo-ifchange"),
    },
)
