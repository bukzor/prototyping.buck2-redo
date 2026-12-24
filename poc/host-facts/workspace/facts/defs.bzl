FactInfo = provider(fields = ["value"])

def _fact_impl(ctx):
    out = ctx.actions.declare_output(ctx.label.name + ".txt")
    ctx.actions.run(
        cmd_args(["/bin/sh", "-c", ctx.attrs.script, "fact", out.as_output()]),
        # `stamp` is the invalidation channel: whatever host-derived value the
        # BUCK file read through read_config(). A changed stamp changes the
        # action digest, so the action re-runs; an unchanged output digest then
        # stops propagation (early cutoff).
        env = {"FACT_STAMP": ctx.attrs.stamp, "FACT_PATH": ctx.attrs.path},
        category = "fact",
        local_only = True,
    )
    return [DefaultInfo(default_output = out), FactInfo(value = out)]

fact = rule(impl = _fact_impl, attrs = {
    "path": attrs.string(default = ""),
    "script": attrs.string(),
    "stamp": attrs.string(default = ""),
})

def _fact_doc_impl(ctx):
    out = ctx.actions.declare_output("facts.json")
    args = cmd_args(["jq", "-n"])
    for name, dep in sorted(ctx.attrs.facts.items()):
        args.add("--rawfile", name, dep[FactInfo].value)
    args.add("$ARGS.named")
    ctx.actions.run(
        cmd_args(["/bin/sh", "-c", 'out="$1"; shift; "$@" > "$out"', "doc", out.as_output(), args]),
        category = "fact_doc",
        local_only = True,
    )
    return [DefaultInfo(default_output = out), FactInfo(value = out)]

fact_doc = rule(impl = _fact_doc_impl, attrs = {
    "facts": attrs.dict(attrs.string(), attrs.dep(providers = [FactInfo])),
})

def _consumer_impl(ctx):
    out = ctx.actions.declare_output(ctx.label.name + ".txt")
    ctx.actions.run(
        cmd_args(["/bin/sh", "-c", 'jq -r "to_entries[] | \\"\\(.key)\\t\\(.value|length)\\"" "$1" > "$2"', "consumer", ctx.attrs.doc[FactInfo].value, out.as_output()]),
        category = "consumer",
        local_only = True,
    )
    return [DefaultInfo(default_output = out)]

consumer = rule(impl = _consumer_impl, attrs = {
    "doc": attrs.dep(providers = [FactInfo]),
})

def _fact_src_impl(ctx):
    out = ctx.actions.declare_output(ctx.label.name + ".txt")
    ctx.actions.run(
        cmd_args(
            ["/bin/sh", "-c", ctx.attrs.script, "fact", out.as_output()],
            hidden = ctx.attrs.srcs,
        ),
        env = {"FACT_PATH": ctx.attrs.path},
        category = "fact",
        local_only = True,
    )
    return [DefaultInfo(default_output = out), FactInfo(value = out)]

# Like `fact`, but declares in-project sources (here: symlinks pointing out of
# the project) as action inputs.
fact_src = rule(impl = _fact_src_impl, attrs = {
    "path": attrs.string(default = ""),
    "script": attrs.string(),
    "srcs": attrs.list(attrs.source()),
})

def _tick_impl(ctx):
    out = ctx.actions.declare_output(ctx.label.name + ".done")
    ctx.actions.run(
        cmd_args(
            ["/bin/sh", "-c", 'date +%s%N > "$1" && : > "$2"', "tick", ctx.attrs.stamp_path, out.as_output()],
            hidden = ctx.attrs.srcs,
        ),
        category = "tick",
        local_only = True,
    )
    return [DefaultInfo(default_output = out)]

# Rewrites an in-project source file (`stamp_path`) on every run. Every action
# that lists that file as an input (this one included) sees a new digest on the
# next command, via the file watcher, and re-runs: Buck2's `redo-always`.
# Its own output is a constant empty file, so depending on it costs nothing.
tick = rule(impl = _tick_impl, attrs = {
    "srcs": attrs.list(attrs.source()),
    "stamp_path": attrs.string(),
})
