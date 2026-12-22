# A list of available rules and their signatures can be found here: https://buck2.build/docs/prelude/globals/

_NOW = read_config("clock", "now")

# Changes on every bin/buck2 invocation. Depend on it to rerun every build;
# dependents whose output comes out unchanged stop the rebuild there.
genrule(
    name = "now.txt",
    out = "now.txt",
    cmd = "echo '{}' > $OUT".format(_NOW) if _NOW else "echo >&2 'clock.now is unset: use bin/buck2'; exit 1",
    visibility = ["PUBLIC"],
)

# The current time, truncated to the hour.
genrule(
    name = "hourly.txt",
    out = "hourly.txt",
    cmd = "cut -c1-13 $(location :now.txt) > $OUT",
    visibility = ["PUBLIC"],
)
