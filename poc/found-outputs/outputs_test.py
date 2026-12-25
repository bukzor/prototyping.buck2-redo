"""Targets share outputs that nobody declared, which default.o.do makes."""

import re
from collections.abc import Iterator, Mapping
from os import environ
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

APP = "//app:app"
TOOL = "//tool:tool"
UTIL_O = """\
util.o is made of:
#include "util.h"
int util() { return VERSION; }
#define VERSION 1
"""
GEN_O = """\
gen.o is made of:
#include "gen.h"
int one() { return 0; }
int two() { return 0; }
int one();
int two();
"""

pytestmark = pytest.mark.skipif(
    "PATCHED_BUCK2" not in environ, reason="set PATCHED_BUCK2: see the README"
)


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    with copy_project(POC, tmp_path) as project:
        yield project


def write(project: Project, path: str, text: str):
    _ = (project.workspace / path).write_text(text)


def build(project: Project, *targets: str) -> list[str]:
    """Build the targets, and return each run of a script, such as `lib/util.o given 0`."""
    log = project.root / "events.json-lines"
    log.unlink(missing_ok=True)
    _ = project.buck2("build", *targets, "--event-log", str(log))
    ran: list[str] = []
    for line in project.buck2("log", "what-ran", str(log)).splitlines():
        _, action, how, *_ = line.split("\t")
        # A dep file can show that nothing an action used has changed. Then it did not run.
        if how != "dep_file":
            ran += re.findall(r" \(redo (.*)\)$", action)
    return sorted(ran)


def redo_package(project: Project, name: str, target: str, files: Mapping[str, str]):
    project.write_package(
        name,
        'load("//:redo.bzl", "redo", "redo_files")\n'
        'redo_files(name = "files", srcs = glob(["**"], exclude = ["BUCK"]))\n'
        f'redo(name = "{target}", files = ":files")\n',
    )
    for path, text in files.items():
        write(project, f"{name}/{path}", text)


def failure(project: Project, target: str):
    result = project.run("timeout", "60", "bin/buck2", "build", target)
    assert result.returncode not in (0, 124), result.stderr
    return result.stderr


class DescribeAnOutputThatNobodyDeclared:
    def it_is_made_by_a_default_script(self, project: Project):
        """That includes gen.o, from gen.c and gen.h, which are built too."""
        assert project.output(APP) == "app links:\n" + UTIL_O + GEN_O

    def it_is_built_once_for_two_packages(self, project: Project):
        assert build(project, APP, TOOL).count("lib/util.o given 0") == 1

    def it_is_shared_by_a_later_build(self, project: Project):
        _ = build(project, APP)
        assert not [run for run in build(project, TOOL) if run.startswith("lib/")]

    def it_is_not_built_until_something_asks(self, project: Project):
        assert not [run for run in build(project, TOOL) if "gen" in run]


class WhenSomethingChanges:
    def it_runs_nothing_when_nothing_did(self, project: Project):
        _ = build(project, APP, TOOL)
        assert build(project, APP, TOOL) == []

    def it_reruns_only_what_used_a_header(self, project: Project):
        _ = build(project, APP, TOOL)
        write(project, "lib/util.h", "#define VERSION 2\n")
        ran = ["app/app given 3", "lib/util.o given 0", "tool/tool given 2"]
        assert build(project, APP, TOOL) == ran
        assert "VERSION 2" in project.output(TOOL)

    def it_follows_a_new_request(self, project: Project):
        _ = build(project, APP, TOOL)
        write(project, "tool/modules.txt", "gen\n")
        ran = ["tool/objects.txt given 0", "tool/tool given 1", "tool/tool given 2"]
        assert build(project, APP, TOOL) == ran
        assert project.output(TOOL) == "tool links:\n" + GEN_O

    def it_stops_where_an_output_is_the_same(self, project: Project):
        _ = build(project, TOOL)
        script = (project.workspace / "tool/objects.txt.do").read_text()
        write(project, "tool/objects.txt.do", script + "# the same objects\n")
        assert build(project, TOOL) == ["tool/objects.txt given 0"]

    def it_prefers_a_new_script_to_the_default(self, project: Project):
        _ = build(project, TOOL)
        write(project, "lib/util.o.do", "echo special\n")
        assert project.output(TOOL) == "tool links:\nspecial\n"
        (project.workspace / "lib/util.o.do").unlink()
        assert project.output(TOOL) == "tool links:\n" + UTIL_O

    def it_forgets_everything_when_the_daemon_restarts(self, project: Project):
        first = build(project, TOOL)
        _ = project.buck2("kill")
        assert build(project, TOOL) == first


class WhenAScriptAsksForTheImpossible:
    @pytest.mark.parametrize("target", ["a", "b"])
    def it_reports_a_cycle(self, project: Project, target: str):
        scripts = {
            "a.do": "redo-ifchange x.found; cat x.found",
            "b.do": "redo-ifchange y.found; cat y.found",
            "x.found.do": "redo-ifchange y.found; cat y.found",
            "y.found.do": "redo-ifchange x.found; cat x.found",
        }
        redo_package(project, "bad", target, scripts)
        stderr = failure(project, f"//bad:{target}")
        assert "Dependency cycle detected" in stderr
        assert "redo//:bad/x.found" in stderr and "redo//:bad/y.found" in stderr

    def it_names_both_when_no_script_makes_it(self, project: Project):
        redo_package(project, "bad", "a", {"a.do": "redo-ifchange nonesuch.o"})
        message = "bad/a asks for bad/nonesuch.o, which no script makes"
        assert message in failure(project, "//bad:a")

    def it_names_both_when_the_package_is_not_in_deps(self, project: Project):
        redo_package(project, "bad", "a", {"a.do": "redo-ifchange ../lib/util.o"})
        message = "bad/a asks for lib/util.o, which is not in its package, nor in deps"
        assert message in failure(project, "//bad:a")

    def it_names_the_output_whose_script_fails(self, project: Project):
        scripts = {"a.do": "redo-ifchange x.o", "default.o.do": "echo oops >&2; exit 3"}
        redo_package(project, "bad", "a", scripts)
        stderr = failure(project, "//bad:a")
        assert "redo//:bad/x.o" in stderr and "oops" in stderr

    def it_ends_when_the_names_get_too_long(self, project: Project):
        scripts = {"a.do": "redo-ifchange a.x", "default.x.do": 'redo-ifchange "$1.x"'}
        redo_package(project, "bad", "a", scripts)
        assert "too long (os error 36)" in failure(project, "//bad:a")


class DescribeQueries:
    def it_finds_all_that_a_source_may_affect(self, project: Project):
        out = project.buck2("uquery", "rdeps(//..., owner(lib/util.c))")
        assert {f"root{APP}", f"root{TOOL}"} <= set(out.split())

    def it_sees_the_package_but_not_the_output(self, project: Project):
        _ = build(project, APP)
        out = project.buck2("cquery", f"deps({APP})")
        assert "root//lib:files" in out and "util.o" not in out

    def it_sees_the_actions_with_aquery(self, project: Project):
        assert "redo//:lib/util.o" in project.buck2("aquery", f"deps({APP})")

    def it_misses_the_output_in_the_list_of_anon_targets(self, project: Project):
        _ = build(project, APP)
        out = project.buck2("debug", "anon-targets", APP)
        assert "redo//:app/app" in out and "util.o" not in out
