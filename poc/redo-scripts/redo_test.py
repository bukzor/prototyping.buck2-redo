"""Redo scripts ask for what they need while they run, and buck2 tracks it."""

import re
import subprocess
from collections.abc import Iterator
from pathlib import Path
from shutil import which

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

INDEX = "//site:index.html"
GUIDE = "//guide:redo[guide.md]"
DEPLOY = "//ship:deploy.txt"
ROLLBACK = "//ship:rollback.txt"


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    with copy_project(POC, tmp_path) as project:
        yield project


def write(project: Project, path: str, *lines: str):
    file = project.workspace / path
    file.parent.mkdir(parents=True, exist_ok=True)
    _ = file.write_text("".join(line + "\n" for line in lines))


def edit(project: Project, path: str, old: str, new: str):
    file = project.workspace / path
    before = file.read_text()
    assert old in before, before
    _ = file.write_text(before.replace(old, new))


def build(project: Project, target: str = INDEX):
    """Build it, and return what ran: "LABEL", or "NAME given N" for a script.

    N counts the built files that it had already asked for.
    """
    log = project.root / "events.json-lines"
    log.unlink(missing_ok=True)
    _ = project.buck2("build", target, "--event-log", str(log))
    ran: list[str] = []
    for line in project.buck2("log", "what-ran", str(log)).splitlines():
        _, action, executor, *_ = line.split("\t")
        found = re.fullmatch(r"root(\S+) \(\S+\) \((\S+) ?(.*)\)", action)
        assert found, line
        if executor != "dep_file":  # it was skipped: no change to a source that it used
            ran.append(found[3] if found[2] == "redo" else found[1])
    return sorted(ran)


def output(project: Project, *script: str):
    """What a script in guide/ makes."""
    write(project, "guide/new.do", *script)
    return project.output("//guide:redo[new]")


def failure(project: Project, target: str = "//guide:redo[new]"):
    """What buck2 prints when the build fails. It must not hang."""
    result = project.run("timeout", "60", "bin/buck2", "build", target)
    assert result.returncode not in (0, 124), result.stderr
    return result.stderr


INTRO = "Ship puts your work in front of users.\n"
COMMANDS = "commands.txt given 0"


class DescribeTheGuide:
    def it_runs_again_each_time_that_it_asks_for_a_built_file(self, project: Project):
        assert build(project) == sorted(
            [
                *("guide.md given 0", COMMANDS, "guide.md given 1"),
                *(DEPLOY, "guide.md given 2", ROLLBACK, "guide.md given 3", INDEX),
            ]
        )
        assert project.output(GUIDE) == (
            f"{INTRO}ship deploy [--force]\nship rollback [--to VERSION]\n"
        )

    def it_runs_nothing_when_nothing_changed(self, project: Project):
        _ = build(project)
        assert build(project) == []

    def it_skips_the_attempts_before_a_change(self, project: Project):
        _ = build(project)
        edit(project, "ship/ship", "[--to VERSION]", "[--last]")
        # commands.txt and deploy.txt come out the same.
        ran = [COMMANDS, "guide.md given 3", DEPLOY, ROLLBACK, INDEX]
        assert build(project) == sorted(ran)
        assert "ship rollback [--last]\n" in project.output(GUIDE)

    def it_repeats_the_attempts_after_a_change(self, project: Project):
        _ = build(project)
        write(project, "guide/intro.md", "Ship is quick.")
        ran = [f"guide.md given {n}" for n in range(4)]
        assert build(project) == sorted([*ran, INDEX])

    def it_forgets_what_it_no_longer_asks_for(self, project: Project):
        _ = build(project)
        edit(project, "ship/ship", "echo deploy; ", "")
        _ = build(project)
        assert "deploy" not in project.output(GUIDE)
        edit(project, "ship/BUCK", '["deploy", "rollback"]', '["rollback"]')
        edit(project, "guide/BUCK", '"//ship:deploy.txt", ', "")
        assert INDEX not in build(project)

    def it_ignores_a_change_to_a_file_that_it_did_not_ask_for(self, project: Project):
        write(project, "guide/other.md", "other")
        write(project, "guide/other.txt.do", "exit 1")
        _ = build(project)
        write(project, "guide/other.md", "changed")
        write(project, "guide/other.txt.do", "exit 2")
        assert build(project) == []

    def it_runs_again_for_a_new_file_since_it_might_list_it(self, project: Project):
        _ = build(project)
        write(project, "guide/other.md", "other")
        assert build(project) == [f"guide.md given {n}" for n in range(4)]

    @pytest.mark.skipif(which("redo") is None, reason="needs redo")
    def it_is_what_redo_makes(self, project: Project):
        write(project, "ship/default.txt.do", "redo-ifchange ship", "./ship $2 --help")
        result = project.run("redo", "guide/guide.md")
        assert result.returncode == 0, result.stderr
        made = (project.workspace / "guide/guide.md").read_text()
        for path in ("guide/guide.md", "ship/default.txt.do"):
            (project.workspace / path).unlink()
        for path in ("commands.txt", "deploy.txt", "rollback.txt"):
            (project.workspace / "ship" / path).unlink()
        assert project.output(GUIDE) == made


class DescribeAScript:
    def it_may_be_in_any_language(self, project: Project):
        assert output(project, "#!/usr/bin/env python3", "print(6 * 7)") == "42\n"

    def it_is_named_its_target_and_a_file_to_write(self, project: Project):
        assert output(project, 'echo "$1 $2" > "$3"') == "new new\n"

    def it_stops_at_an_error_if_it_has_no_shebang(self, project: Project):
        write(project, "guide/new.do", "false", "echo done")
        assert "guide/new.do: exit status 1" in failure(project)

    def it_must_not_write_to_both_stdout_and_the_file(self, project: Project):
        write(project, "guide/new.do", "echo a", "echo b > $3")
        assert "guide/new.do wrote to both stdout and $3" in failure(project)

    def it_makes_an_empty_file_if_it_writes_nothing(self, project: Project):
        """redo would make no file. buck2 needs one."""
        assert output(project, "redo-ifchange intro.md") == ""

    def it_stops_when_it_asks_for_a_built_file(self, project: Project):
        log = project.root / "log"
        ask = "redo-ifchange ../ship/deploy.txt"
        _ = output(project, f"echo start >> {log}", ask, f"echo end >> {log}")
        assert log.read_text().split() == ["start", "start", "end"]

    def it_may_ask_from_another_directory(self, project: Project):
        lines = ("redo-ifchange ../ship/ship", "cd ../ship", "redo-ifchange deploy.txt")
        assert output(project, *lines, "cat deploy.txt") == "ship deploy [--force]\n"

    def it_may_be_in_a_subdirectory(self, project: Project):
        lines = ("redo-ifchange ../intro.md", "cat ../intro.md")
        write(project, "guide/sub/new.do", *lines)
        assert project.output("//guide:redo[sub/new]") == INTRO

    def it_cannot_change_what_it_is_given(self, project: Project):
        assert output(project, "redo-ifchange intro.md", "echo oops >> intro.md") == ""
        assert (project.workspace / "guide/intro.md").read_text() == INTRO

    def it_may_ask_twice_for_a_file_that_is_read_only(self, project: Project):
        ask = "redo-ifchange intro.md ./intro.md new.do; redo-ifchange intro.md new.do"
        write(project, "guide/new.do", ask, "cat intro.md")
        for path in ("guide/intro.md", "guide/new.do"):
            (project.workspace / path).chmod(0o444)
        assert project.output("//guide:redo[new]") == INTRO

    def it_may_ask_twice_for_a_built_file(self, project: Project):
        file = "../ship/deploy.txt"
        write(project, "guide/new.do", f"redo-ifchange {file} ../guide/{file}")
        assert build(project, "//guide:redo[new]") == [DEPLOY, "new given 0", "new given 1"]

    def it_does_not_find_the_project_around_it(self, project: Project):
        _ = subprocess.run(["git", "init", "-q", project.workspace], check=True)
        find = "git rev-parse --show-toplevel || echo none"
        assert output(project, find, 'echo "${OLDPWD:-none}"') == "none\nnone\n"

    def it_cannot_be_a_default_script(self, project: Project):
        write(project, "guide/default.md.do", "echo $2")
        stderr = failure(project, GUIDE)
        assert "default.md.do: default scripts are not supported" in stderr

    def it_cannot_make_a_file_that_is_there_already(self, project: Project):
        write(project, "guide/intro.md.do", "echo intro")
        assert "two files would be at guide/intro.md" in failure(project, GUIDE)


class WhenAScriptListsFiles:
    def it_sees_all_that_it_may_ask_for(self, project: Project):
        """Even a target that is not built yet, but not its own."""
        write(project, "guide/sub/file")
        assert output(project, "ls", "ls ../ship").split() == [
            *("guide.md", "guide.md.do", "intro.md", "new.do", "sub"),
            *("commands.txt", "commands.txt.do", "deploy.txt", "rollback.txt", "ship"),
        ]
        find = "find . -type f | sort; [ -e intro.md ]; [ ! -e other ]"
        assert output(project, find).split() == [
            *("./guide.md", "./guide.md.do", "./intro.md", "./new.do", "./sub/file")
        ]

    def it_follows_files_that_come_and_go(self, project: Project):
        lines = ("for f in *.md; do", "redo-ifchange $f; cat $f; done")
        (project.workspace / "guide/guide.md.do").unlink()
        assert output(project, *lines) == INTRO
        write(project, "guide/a.md", "a")
        assert project.output("//guide:redo[new]") == f"a\n{INTRO}"
        _ = (project.workspace / "guide/a.md").rename(project.workspace / "guide/z.md")
        assert project.output("//guide:redo[new]") == f"{INTRO}a\n"
        (project.workspace / "guide/z.md").unlink()
        assert project.output("//guide:redo[new]") == INTRO


class DescribeASource:
    def it_is_tracked_when_a_target_gives_it_another_name(self, project: Project):
        with (project.workspace / "ship/BUCK").open("a") as f:
            _ = f.write(
                'export_file(name="tool", src="ship", mode="reference", visibility=["PUBLIC"])'
            )
        edit(project, "guide/BUCK", "deps = [", 'deps = ["//ship:tool", ')
        lines = ("redo-ifchange ../ship/tool", "../ship/tool deploy --help")
        assert output(project, *lines) == "ship deploy [--force]\n"
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.output("//guide:redo[new]") == "ship deploy [--dry-run]\n"

    def it_is_tracked_when_its_name_is_odd(self, project: Project):
        name = " an  odd $name "
        lines = (f"redo-ifchange './{name}'", f"cat './{name}'")
        write(project, f"guide/{name}", "one")
        assert output(project, *lines) == "one\n"
        write(project, f"guide/{name}", "two")
        assert project.output("//guide:redo[new]") == "two\n"

    def it_must_not_have_a_tab_in_its_name(self, project: Project):
        write(project, "guide/a\tb")
        assert "a tab or a newline is in the name" in failure(project, GUIDE)

    def it_is_tracked_in_another_cell(self, project: Project):
        with (project.workspace / "guide/BUCK").open() as f:
            build_file = f.read().split("    visibility")[0] + ")\n"
        path = "toolchains/other"
        write(project, f"{path}/BUCK", build_file.replace("//:", "@root//:"))
        write(project, f"{path}/new.do", "redo-ifchange file", "cat file")
        write(project, f"{path}/file", "one")
        assert project.output("toolchains//other:redo[new]") == "one\n"
        write(project, f"{path}/file", "two")
        assert project.output("toolchains//other:redo[new]") == "two\n"

    def it_is_built_only_if_asked_for_when_it_is_generated(self, project: Project):
        broken = 'genrule(name="broken", out="broken", cmd="exit 1")\n'
        edit(project, "guide/BUCK", "redo(\n", broken + "redo(\n")
        edit(project, "guide/BUCK", 'exclude = ["BUCK"])', 'exclude = ["BUCK"]) + [":broken"]')
        assert INTRO in project.output(GUIDE)

    def it_is_tracked_when_it_is_a_link(self, project: Project):
        (project.workspace / "guide/link.md").symlink_to("intro.md")
        assert output(project, "redo-ifchange link.md", "cat link.md") == INTRO
        write(project, "guide/intro.md", "Ship is quick.")
        assert project.output("//guide:redo[new]") == "Ship is quick.\n"

    def it_is_tracked_by_mode_too(self, project: Project):
        lines = ("redo-ifchange intro.md", "[ -x intro.md ] && echo yes || echo no")
        assert output(project, *lines) == "no\n"
        (project.workspace / "guide/intro.md").chmod(0o755)
        assert project.output("//guide:redo[new]") == "yes\n"

    def it_is_the_same_after_a_failure_is_undone(self, project: Project):
        lines = ("redo-ifchange intro.md", "grep Ship intro.md")
        assert output(project, *lines) == INTRO
        write(project, "guide/intro.md", "oops")
        _ = failure(project)
        write(project, "guide/intro.md", INTRO.strip())
        assert project.output("//guide:redo[new]") == INTRO


class WhenAScriptFails:
    def it_fails_the_build_until_it_is_fixed(self, project: Project):
        lines = ("redo-ifchange intro.md", "echo >&2 oops")
        write(project, "guide/new.do", *lines, "exit 7")
        stderr = failure(project)
        assert "oops" in stderr
        assert "guide/new.do: exit status 7" in stderr
        assert output(project, *lines, "cat intro.md") == INTRO

    def it_says_which_file_it_may_not_ask_for(self, project: Project):
        write(project, "guide/new.do", "redo-ifchange ../site/index.html")
        assert (
            "guide/new.do asks for site/index.html, which is not in its package, nor in deps"
            in failure(project)
        )

    def it_says_which_file_was_deleted(self, project: Project):
        _ = build(project)
        (project.workspace / "guide/intro.md").unlink()
        assert "guide/guide.md.do asks for guide/intro.md, which" in failure(project, INDEX)
        write(project, "guide/intro.md", INTRO.strip())
        assert INDEX not in build(project)


class WhenThereIsACycle:
    def it_is_reported_for_a_script_that_asks_for_itself(self, project: Project):
        write(project, "guide/new.do", "redo-ifchange new")
        assert "Dependency cycle detected" in failure(project)

    def it_is_reported_for_scripts_that_ask_for_each_other(self, project: Project):
        write(project, "guide/new.do", "redo-ifchange intro.md", "redo-ifchange other")
        write(project, "guide/other.do", "redo-ifchange new")
        assert "Dependency cycle detected" in failure(project)


class WhenAScriptIsCareless:
    @pytest.mark.parametrize(
        "ask",
        [
            pytest.param("redo-ifchange {} || :", id="ignores the status"),
            pytest.param("redo-ifchange {} || exit 0", id="exits early"),
            pytest.param("redo-ifchange {} | cat", id="asks in a pipeline"),
            pytest.param("x=$(redo-ifchange {}) || :", id="asks in a subshell"),
            pytest.param("(sleep 1; redo-ifchange {}) &", id="does not wait"),
        ],
    )
    def it_still_gets_a_built_file(self, project: Project, ask: str):
        file = "../ship/deploy.txt"
        text = output(project, ask.format(file), f"cat {file} || echo missing")
        assert text == "ship deploy [--force]\n"

    def it_may_ask_for_nonsense_once_it_should_have_stopped(self, project: Project):
        file = "../ship/deploy.txt"
        lines = (f"redo-ifchange {file} || :", f'redo-ifchange "$(wc -l < {file})"')
        write(project, "guide/1.do", "echo one")
        assert output(project, *lines, "cat 1") == "one\n"

    def it_may_ask_for_several_files_at_once(self, project: Project):
        lines = ("redo-ifchange intro.md & redo-ifchange ../ship/deploy.txt & wait",)
        text = output(project, *lines, "cat intro.md ../ship/deploy.txt || :")
        assert text == INTRO + "ship deploy [--force]\n"

    @pytest.mark.parametrize("path", ["intro.md", "guide.md", "../ship/deploy.txt"])
    def it_cannot_read_a_file_it_did_not_ask_for(self, project: Project, path: str):
        write(project, "guide/new.do", f"cat {path}")
        assert f"{path}: Permission denied" in failure(project)
        # If it hides that, it is wrong, but the same way every time.
        assert output(project, f"cat {path} || echo missing") == "missing\n"

    @pytest.mark.parametrize("command", ["always", "ifcreate", "stamp"])
    def it_cannot_ignore_a_missing_redo_command(self, project: Project, command: str):
        write(project, "guide/new.do", f"redo-{command} x || :")
        assert f"redo-{command} is not supported" in failure(project)

    def it_is_out_of_date_if_it_reads_the_source_tree(self, project: Project):
        """Nothing stops an absolute path, here or in any other local action."""
        intro = project.workspace / "guide/intro.md"
        assert output(project, f"cat {intro}") == INTRO
        write(project, "guide/intro.md", "Ship is quick.")
        assert build(project, "//guide:redo[new]") == []


@pytest.mark.parametrize(
    "script",
    [
        *("bin/attempt", "bin/buck2", "bin/redo-ifchange"),
        *("guide/guide.md.do", "ship/ship"),
    ],
)
def test_shellcheck(script: str):
    _ = subprocess.run(["shellcheck", POC / "workspace" / script], check=True)
