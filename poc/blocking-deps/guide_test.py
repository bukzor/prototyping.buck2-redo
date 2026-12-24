"""A guide depends on what its page includes, though no BUCK file says so."""

import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

GUIDE = "root//guide:guide.md"
DEPLOY = "root//ship:deploy.txt"
ROLLBACK = "root//ship:rollback.txt"

EXPORT_RENDER = 'export_file(name="render", visibility=["PUBLIC"])\n'


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    with copy_project(POC, tmp_path) as project:
        yield project


def edit(project: Project, path: str, old: str, new: str):
    file = project.workspace / path
    before = file.read_text()
    assert old in before, before
    _ = file.write_text(before.replace(old, new))


def include(project: Project, *targets: str):
    page = "".join(f"{{{{include {target}}}}}\n" for target in targets)
    _ = (project.workspace / "guide/guide.md.in").write_text(page)


def rendered(project: Project):
    """Build the guide, and return when it was last rendered."""
    path = project.buck2("build", GUIDE, "--show-full-simple-output").strip()
    return Path(path).stat().st_mtime_ns


class DescribeGuide:
    def it_builds_what_the_page_includes(self, project: Project):
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--force]\n"

    def it_shares_that_work_with_other_builds(self, project: Project):
        _ = project.build(GUIDE)
        assert project.build(DEPLOY) == set()

    def it_updates_when_the_included_text_changes(self, project: Project):
        _ = project.build(GUIDE)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--dry-run]\n"

    def it_updates_when_the_page_changes(self, project: Project):
        _ = project.build(GUIDE)
        edit(project, "guide/guide.md.in", "To deploy", "To ship")
        assert project.output(GUIDE) == "To ship, run:\nship deploy [--force]\n"

    def it_is_not_rendered_again_when_the_included_text_is_the_same(
        self, project: Project
    ):
        before = rendered(project)
        assert rendered(project) == before
        edit(project, "ship/ship", "# The tool", "# A tool")
        assert rendered(project) == before

    def it_remembers_across_daemons(self, project: Project):
        before = rendered(project)
        _ = project.buck2("kill")
        assert rendered(project) == before
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert rendered(project) != before


class WhenThePageIncludesSomethingElse:
    def it_depends_on_the_new_include_and_not_the_old(self, project: Project):
        _ = project.build(GUIDE)
        include(project, ROLLBACK)
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"

        before = rendered(project)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert rendered(project) == before
        edit(project, "ship/ship", "[--to VERSION]", "[VERSION]")
        assert project.output(GUIDE) == "ship rollback [VERSION]\n"

    def it_forgets_an_include_that_no_longer_exists(self, project: Project):
        _ = project.build(GUIDE)
        include(project, ROLLBACK)
        edit(project, "ship/BUCK", '"deploy", ', "")
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"


class WhenAnIncludedPageHasIncludes:
    def it_follows_them(self, project: Project):
        project.write_package(
            "help",
            """
load("//:redo.bzl", "redo")
redo(name = "all.txt", script = "list")
""",
        )
        script = project.workspace / "help/list"
        _ = script.write_text(
            f"#!/bin/bash\nset -e\nfor t in {DEPLOY} {ROLLBACK}; do\n"
            + '  path="$(bin/buck2-redo-ifchange "$t")"; cat "$path"\ndone\n'
        )
        script.chmod(0o755)
        include(project, "//help:all.txt")
        assert project.output(GUIDE) == (
            "ship deploy [--force]\nship rollback [--to VERSION]\n"
        )
        edit(project, "ship/ship", "[--to VERSION]", "[VERSION]")
        assert project.output(GUIDE) == "ship deploy [--force]\nship rollback [VERSION]\n"


class WhenAnIncludeCannotBeBuilt:
    def it_fails_and_then_recovers(self, project: Project):
        _ = project.build(GUIDE)
        include(project, "//ship:typo.txt")
        result = project.run("bin/buck2", "build", GUIDE)
        assert result.returncode != 0
        assert "typo.txt" in result.stderr
        include(project, DEPLOY)
        assert project.output(GUIDE) == "ship deploy [--force]\n"


class WhenPagesIncludeEachOther:
    @pytest.mark.parametrize("length", [1, 2, 3])
    def it_reports_the_cycle(self, project: Project, length: int):
        rules = "".join(
            f'redo(name="{i}", script="//guide:render", srcs=["{i}.in"])\n'
            for i in range(length)
        )
        project.write_package("loop", f'load("//:redo.bzl", "redo")\n{rules}')
        for i in range(length):
            page = project.workspace / f"loop/{i}.in"
            _ = page.write_text(f"{{{{include //loop:{(i + 1) % length}}}}}\n")
        guide = project.workspace / "guide/BUCK"
        _ = guide.write_text(guide.read_text() + EXPORT_RENDER)

        result = project.run("timeout", "20", "bin/buck2", "build", "//loop:0")
        assert result.returncode not in (0, 124), result.stderr
        assert "dependency cycle: root//loop:" in result.stderr


class DescribeNestedBuild:
    def it_is_refused_if_a_file_changed_since_the_build_began(self, project: Project):
        edit(project, "guide/render", "while IFS=", "sleep 3\nwhile IFS=")
        command = ["bin/buck2", "build", GUIDE]
        with subprocess.Popen(
            command, cwd=project.workspace, stderr=subprocess.PIPE, text=True
        ) as build:
            time.sleep(2)
            _ = (project.workspace / "unrelated.txt").write_text("")
            _, stderr = build.communicate(timeout=40)
        assert build.returncode != 0
        assert "Recursive invocation of Buck, with a different state" in stderr

    def it_is_refused_if_its_config_differs(self, project: Project):
        project.write_package(
            "probe",
            f"""genrule(
                name="probe",
                out="o",
                cmd="NOW=other bin/buck2 build {DEPLOY} > $OUT",
                repo_relative_root=True,
            )""",
        )
        result = project.run("bin/buck2", "build", "//probe:probe")
        assert result.returncode != 0
        assert "Recursive invocation of Buck, with a different state" in result.stderr


@pytest.mark.parametrize(
    "script", ["bin/buck2", "bin/redo", "guide/render", "ship/ship"]
)
def test_shellcheck(script: str):
    _ = subprocess.run(["shellcheck", POC / "workspace" / script], check=True)
