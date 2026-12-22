"""Depend on things outside the project, where buck2 cannot see changes.

A stamp is a small rule that looks at the outside thing on every build. Rules
that use the thing depend on its stamp, and so rerun only when the stamp's
output changes:

    external_file("hostname", "/etc/hostname")
    genrule(
        name = "greeting",
        out = "greeting",
        cmd = ": $(location :hostname); sed 's/^/hello /' /etc/hostname > $OUT",
    )

buck2 does not check that a rule reading an outside thing depends on its stamp.
A rule that forgets to goes stale.
"""

def external_stamp(name, cmd, after = "//:now.txt"):
    """Run a shell command when `after` changes: by default, on every build.

    Its output is the stamp. Paths are relative to the project root.
    """
    native.genrule(
        name = name,
        out = name,
        cmd = ": $(location {}); ({}) > $OUT".format(after, cmd),
        repo_relative_root = True,
        visibility = ["PUBLIC"],
    )

def external_file(name, path):
    """A stamp that changes when a file's content does, or its existence.

    Hashes the file only when its stat changes. ctime (%z) catches an edit that
    preserves both size and mtime.
    """
    stamp = "if [ -e '{path}' ]; then {cmd}; else echo absent; fi"
    external_stamp(
        name = name + ".stat",
        cmd = stamp.format(path = path, cmd = "stat -Lc '%i %s %y %z' '{}'".format(path)),
    )
    external_stamp(
        name = name,
        cmd = stamp.format(path = path, cmd = "sha256sum < '{}'".format(path)),
        after = ":" + name + ".stat",
    )
