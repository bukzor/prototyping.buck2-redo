"""One attempt at a redo script, and how a request finds its script.

Used by both `redo.bzl` and `redo.bxl`. Paths are from the project root.
"""

RedoInfo = provider(
    doc = "A package's scripts, and what they may ask for.",
    fields = {
        "built": provider_field(dict[str, Artifact]),
        "names": provider_field(Artifact),
        "scripts": provider_field(dict[str, Artifact]),
        "sources": provider_field(dict[str, Artifact]),
        "tools": provider_field(typing.Any),
    },
)

AttemptInfo = provider(fields = {
    "asked": provider_field(DynamicValue),  # resolves to an AskedInfo
    "draft": provider_field(Artifact),
})

AskedInfo = provider(fields = {"paths": provider_field(list[str])})

def join(package, name):
    return package + "/" + name if package else name

def find_script(scripts, path):
    """What makes `path`: path.do, or else default.*.do, the longest match first, here and
    then in each directory above. None if nothing does.
    """
    if path + ".do" in scripts:
        return struct(base = path, do = path + ".do")
    here, _, name = path.rpartition("/")
    parts = name.split(".")
    for _ in range(path.count("/") + 1):
        for i in range(1, len(parts) + 1):
            ext = "".join(["." + part for part in parts[i:]])
            do = join(here, "default{}.do".format(ext))
            if do in scripts and do != path:
                return struct(base = path.removesuffix(ext), do = do)
        here = here.rpartition("/")[0]
    return None

def ready(needs, done):
    """The unfinished scripts that have all they asked for. `needs`: what each asked for."""
    paths = [path for path in needs if all([dep in done for dep in needs[path]])]
    if needs and not paths:
        fail("scripts wait for each other: " + _cycle(needs, done))
    return paths

def _cycle(needs, done):
    seen = [needs.keys()[0]]
    for _ in needs:
        path = [dep for dep in needs[seen[-1]] if dep not in done][0]
        if path in seen:
            return " -> ".join(seen[seen.index(path):] + [path])
        seen.append(path)
    fail("unreachable")

def attempt(actions, info, path, given):
    """Run the script for `path` with the built files it is given. Returns a file that lists
    what else it asked for, and its output, which counts only if that is nothing.
    """
    script = find_script(info.scripts, path)
    n = len(given)
    asked = actions.declare_output("asked/{}".format(n), path)
    draft = actions.declare_output("draft/{}".format(n), path)
    used = actions.declare_output("used/{}".format(n), path)

    # After the first run, buck2 ignores a change to any source that is not in `used`.
    tag = actions.artifact_tag()
    actions.run(
        cmd_args(
            info.tools.attempt,
            draft.as_output(),
            asked.as_output(),
            tag.tag_artifacts(used.as_output()),
            info.names,
            info.tools.redo_ifchange,
            info.scripts[script.do],
            script.do,
            path,
            script.base,
            [[name, file] for name, file in given.items()],
            hidden = tag.tag_artifacts(cmd_args(info.sources.values())),
        ),
        category = "redo",
        dep_files = {"sources": tag},
        identifier = "{} given {}".format(path, n),
    )
    return struct(asked = asked, draft = draft)

def _read_asked_impl(actions, asked):
    _unused = actions  # buildifier: disable=unused-variable
    return [AskedInfo(paths = asked.read_string().splitlines())]

_read_asked = dynamic_actions(
    impl = _read_asked_impl,
    attrs = {"asked": dynattrs.artifact_value()},
)

def _attempt_rule_impl(ctx):
    it = attempt(ctx.actions, ctx.attrs.redo[RedoInfo], ctx.attrs.path, ctx.attrs.given)
    asked = ctx.actions.dynamic_output_new(_read_asked(asked = it.asked))
    return [DefaultInfo(default_output = it.draft), AttemptInfo(asked = asked, draft = it.draft)]

# For `redo.bxl`, which uses it as an anonymous target.
attempt_rule = rule(
    impl = _attempt_rule_impl,
    attrs = {
        "given": attrs.dict(attrs.string(), attrs.source()),
        "path": attrs.string(),
        "redo": attrs.dep(providers = [RedoInfo]),
    },
)
