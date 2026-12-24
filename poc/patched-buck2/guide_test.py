"""With a small patch, buck2 itself tracks what an action finds it needs."""

import json
import subprocess
import time
from collections.abc import Iterator
from os import environ
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

GUIDE = "root//guide:guide.md"
DEPLOY = "root//ship:deploy.txt"
ROLLBACK = "root//ship:rollback.txt"

needs_patched_buck2 = pytest.mark.skipif(
    "PATCHED_BUCK2" not in environ, reason="set PATCHED_BUCK2: see the README"
)


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    with copy_project(POC, tmp_path) as project:
        yield project


def edit(project: Project, path: str, old: str, new: str):
    file = project.workspace / path
    before = file.read_text()
    assert old in before, before
    _ = file.write_text(before.replace(old, new))


def include(project: Project, target: str):
    page = project.workspace / "guide/guide.md.in"
    _ = page.write_text(f"{{{{include {target}}}}}\n")


@needs_patched_buck2
class DescribeGuide:
    def it_builds_what_the_page_includes(self, project: Project):
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--force]\n"

    def it_runs_nothing_when_nothing_changed(self, project: Project):
        _ = project.build(GUIDE)
        assert project.build(GUIDE) == set()

    def it_updates_when_the_included_text_changes(self, project: Project):
        _ = project.build(GUIDE)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.build(GUIDE) == {DEPLOY, GUIDE}
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--dry-run]\n"

    def it_is_not_rendered_again_when_the_included_text_is_the_same(
        self, project: Project
    ):
        _ = project.build(GUIDE)
        edit(project, "ship/ship", "# The tool", "# A tool")
        assert project.build(GUIDE) == {DEPLOY}

    def it_follows_a_changed_include(self, project: Project):
        _ = project.build(GUIDE)
        include(project, ROLLBACK)
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.build(GUIDE) == {ROLLBACK}
        edit(project, "ship/ship", "[--to VERSION]", "[VERSION]")
        assert project.output(GUIDE) == "ship rollback [VERSION]\n"

    def it_forgets_an_include_that_no_longer_exists(self, project: Project):
        _ = project.build(GUIDE)
        include(project, ROLLBACK)
        edit(project, "ship/BUCK", '"deploy", ', "")
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"

    def it_follows_the_includes_of_an_included_page(self, project: Project):
        project.write_package(
            "help",
            'load("//:redo.bzl", "redo")\n'
            + 'redo(name="all.txt", script="list", visibility=["PUBLIC"])',
        )
        script = project.workspace / "help/list"
        _ = script.write_text(
            "#!/bin/bash\nset -e\n"
            + f"cat $(bin/buck2-redo-ifchange {DEPLOY} {ROLLBACK})\n"
        )
        script.chmod(0o755)
        include(project, "//help:all.txt")
        assert project.output(GUIDE) == (
            "ship deploy [--force]\nship rollback [--to VERSION]\n"
        )
        edit(project, "ship/ship", "[--to VERSION]", "[VERSION]")
        assert project.output(GUIDE) == "ship deploy [--force]\nship rollback [VERSION]\n"

    def it_recovers_when_an_include_that_failed_is_fixed(self, project: Project):
        _ = project.build(GUIDE)
        edit(project, "ship/ship", 'echo "ship deploy [--force]"', "exit 3")
        assert project.run("bin/buck2", "build", GUIDE).returncode != 0
        edit(project, "ship/ship", "exit 3", 'echo "ship deploy [--fixed]"')
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--fixed]\n"

    def it_notices_an_edit_made_while_no_daemon_ran(self, project: Project):
        _ = project.build(GUIDE)
        _ = project.buck2("kill")
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--dry-run]\n"


@needs_patched_buck2
class DescribeNestedBuild:
    def it_allows_edits_while_the_outer_build_runs(self, project: Project):
        _ = project.build(DEPLOY)  # so that the daemon is up before the clock starts
        edit(project, "guide/render", "while IFS=", "sleep 3\nwhile IFS=")
        command = ["bin/buck2", "build", GUIDE]
        with subprocess.Popen(
            command, cwd=project.workspace, stderr=subprocess.PIPE, text=True
        ) as build:
            time.sleep(1.5)
            edit(project, "ship/ship", "[--force]", "[--dry-run]")
            _, stderr = build.communicate(timeout=40)
        assert build.returncode == 0, stderr
        # The outer build used the old text, and the next one sees the edit.
        assert project.output(DEPLOY) == "ship deploy [--dry-run]\n"

    def it_is_refused_if_its_config_differs(self, project: Project):
        edit(project, "bin/buck2-redo-ifchange", "buck2 build", "buck2 build -c a.b=c")
        result = project.run("bin/buck2", "build", GUIDE)
        assert result.returncode != 0
        assert "Recursive invocation of Buck, with a different state" in result.stderr

    def it_sees_edits_if_the_outer_build_is_over(self, project: Project):
        """As in a server that an action started, which later runs buck2."""
        _ = project.build(DEPLOY)
        status = json.loads(project.buck2("status"))
        nested = {"BUCK2_DAEMON_UUID": status["daemon_constraints"]["daemon_id"]}
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        path = project.buck2("build", DEPLOY, "--show-full-simple-output", env=nested)
        assert Path(path.strip()).read_text() == "ship deploy [--dry-run]\n"


@pytest.mark.parametrize(
    "script", ["bin/buck2", "bin/buck2-redo-ifchange", "guide/render", "ship/ship"]
)
def test_shellcheck(script: str):
    _ = subprocess.run(["shellcheck", POC / "workspace" / script], check=True)
