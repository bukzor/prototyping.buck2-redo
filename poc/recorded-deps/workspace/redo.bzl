"""Rules whose dependencies are found while they run, as in redo.

    redo(
        name = "guide.md",
        script = "render",
        srcs = ["guide.md.in"],
    )

runs `render guide.md.in > guide.md` from the project root. The script may call
`bin/buck2-redo-ifchange TARGET...` at any point. That builds the targets,
prints their paths, and records them. The script reruns when its declared
inputs change, or the content of anything it recorded last time.

From the next build on, bin/buck2 passes those records back as config, and they
are ordinary declared dependencies.
"""

def _redo_impl(ctx):
    recorded = ctx.actions.artifact_tag()

    # At a path that stays put, so that the next run can find it.
    out = ctx.actions.declare_output(ctx.label.name, has_content_based_path = False)
    record = ctx.actions.declare_output("redo-record", has_content_based_path = False)
    ctx.actions.run(
        cmd_args(
            ctx.attrs._redo,
            out.as_output(),
            record.as_output(),
            ctx.attrs.script,
            ctx.attrs.srcs,
            hidden = [ctx.attrs._ifchange, recorded.tag_artifacts(cmd_args(ctx.attrs.recorded))],
        ),
        category = "redo",
        env = {"REDO_TARGET": str(ctx.label.raw_target())},
        local_only = True,
        # The digests of the declared inputs. Not the recorded ones: learning of
        # those is no reason to rerun the script. bin/redo checks them itself.
        incremental_metadata_ignore_tags = [recorded],
        metadata_env_var = "REDO_INPUTS",
        metadata_path = "redo-inputs.json",
        # Keep the last run's output and record.
        no_outputs_cleanup = True,
    )
    return [DefaultInfo(default_output = out)]

_redo = rule(
    impl = _redo_impl,
    attrs = {
        "recorded": attrs.list(attrs.source(), default = []),
        "script": attrs.source(),
        "srcs": attrs.list(attrs.source(), default = []),
        "_ifchange": attrs.source(default = "//:bin/buck2-redo-ifchange"),
        "_redo": attrs.source(default = "//:bin/redo"),
    },
)

def redo(name, **kwargs):
    label = "{}//{}:{}".format(get_cell_name(), package_name(), name)
    _redo(
        name = name,
        recorded = read_config("redo", label, "").split(),
        visibility = ["PUBLIC"],
        **kwargs
    )
