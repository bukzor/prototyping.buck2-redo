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
    """Build it, and return what ran: "LABEL", or "NAME given N" for a script."""
    log = project.root / "events.json-lines"
    log.unlink(missing_ok=True)
    _ = project.buck2("build", target, "--event-log", str(log))
    ran: list[str] = []
    for line in project.buck2("log", "what-ran", str(log)).splitlines():
        found = re.fullmatch(r"root(\S+) \(\S+\) \((\S+) ?(.*)\)", line.split("\t")[1])
        assert found, line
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
COMMANDS = ["commands.txt given 0", "commands.txt given 1"]


class DescribeTheGuide:
    def it_runs_again_each_time_that_it_asks(self, project: Project):
        assert build(project) == sorted(
            [
                *("guide.md given 0", *COMMANDS, "guide.md given 2"),
                *(DEPLOY, "guide.md given 3", ROLLBACK, "guide.md given 4", INDEX),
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
        ran = ["commands.txt given 1", "guide.md given 4", DEPLOY, ROLLBACK, INDEX]
        assert build(project) == sorted(ran)
        assert "ship rollback [--last]\n" in project.output(GUIDE)

    def it_repeats_the_attempts_after_a_change(self, project: Project):
        _ = build(project)
        write(project, "guide/intro.md", "Ship is quick.")
        ran = [f"guide.md given {n}" for n in (2, 3, 4)]
        assert build(project) == sorted([*ran, INDEX])

    def it_forgets_what_it_no_longer_asks_for(self, project: Project):
        _ = build(project)
        edit(project, "ship/ship", "echo deploy; ", "")
        _ = build(project)
        assert "deploy" not in project.output(GUIDE)
        edit(project, "ship/BUCK", '["deploy", "rollback"]', '["rollback"]')
        edit(project, "guide/BUCK", '"//ship:deploy.txt", ', "")
        assert build(project) == []

    def it_ignores_a_new_file_that_it_does_not_ask_for(self, project: Project):
        _ = build(project)
        write(project, "guide/other.md", "other")
        write(project, "guide/other.txt.do", "exit 1")
        assert build(project) == []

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

    def it_stops_when_it_asks_for_something_new(self, project: Project):
        log = project.root / "log"
        lines = (f"echo start >> {log}", "redo-ifchange intro.md", f"echo end >> {log}")
        _ = output(project, *lines)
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

    def it_cannot_be_a_default_script(self, project: Project):
        write(project, "guide/default.md.do", "echo $2")
        stderr = failure(project, GUIDE)
        assert "default.md.do: default scripts are not supported" in stderr

    def it_cannot_make_a_file_that_is_there_already(self, project: Project):
        write(project, "guide/intro.md.do", "echo intro")
        assert "two files would be at guide/intro.md" in failure(project, GUIDE)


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
        assert build(project) == []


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
        "lines",
        [
            pytest.param(("redo-ifchange intro.md || :",), id="ignores the status"),
            pytest.param(("redo-ifchange intro.md || exit 0",), id="exits early"),
            pytest.param(("redo-ifchange intro.md | cat",), id="asks in a pipeline"),
            pytest.param(("x=$(redo-ifchange intro.md) || :",), id="asks in a subshell"),
            pytest.param(("(sleep 1; redo-ifchange intro.md) &",), id="does not wait"),
        ],
    )
    def it_still_gets_what_it_asked_for(self, project: Project, lines: tuple[str, ...]):
        assert output(project, *lines, "cat intro.md || echo missing") == INTRO

    def it_may_ask_for_nonsense_once_it_should_have_stopped(self, project: Project):
        lines = ("redo-ifchange intro.md || :", 'redo-ifchange "$(wc -l < intro.md).md"')
        write(project, "guide/1.md", "one")
        assert output(project, *lines, "cat 1.md") == "one\n"

    def it_may_ask_for_several_files_at_once(self, project: Project):
        lines = ("redo-ifchange intro.md & redo-ifchange ../ship/deploy.txt & wait",)
        text = output(project, *lines, "cat intro.md ../ship/deploy.txt || :")
        assert text == INTRO + "ship deploy [--force]\n"

    def it_finds_nothing_at_a_path_it_did_not_ask_for(self, project: Project):
        write(project, "guide/new.do", "cat intro.md")
        assert "intro.md: No such file or directory" in failure(project)
        # If it hides that, it is wrong, but the same way every time.
        assert output(project, "cat intro.md || echo missing") == "missing\n"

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
