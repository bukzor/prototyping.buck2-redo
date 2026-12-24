"""A guide depends on what its page includes, and buck2 knows it."""

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

GUIDE = "root//guide:guide.md"
DEPLOY = "root//ship:deploy.txt"
ROLLBACK = "root//ship:rollback.txt"
ALL = "root//help:all.txt"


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


class DescribeGuide:
    def it_builds_only_what_the_page_includes(self, project: Project):
        assert project.build(GUIDE) == {GUIDE, DEPLOY}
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
        include(project, "//ship:rollback.txt")
        assert project.build(GUIDE) == {GUIDE, ROLLBACK}
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"

    def it_follows_includes_in_a_generated_page(self, project: Project):
        include(project, "//help:all.txt")
        assert project.output(GUIDE) == (
            "ship deploy [--force]\nship rollback [--to VERSION]\n"
        )
        edit(project, "ship/ship", "echo deploy; ", "")
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"

    def it_refuses_an_include_that_is_not_listed(self, project: Project):
        include(project, "//ship:all.in")
        result = project.run("bin/buck2", "build", GUIDE)
        assert result.returncode != 0
        assert "//ship:all.in is included, but is not in may_include" in result.stderr

    def it_is_visible_to_queries(self, project: Project):
        found = project.buck2("uquery", f"rdeps(//..., {DEPLOY})").split()
        assert {GUIDE, ALL} <= set(found)


class WhenPagesMayIncludeEachOther:
    def it_reports_the_cycle(self, project: Project):
        project.write_package(
            "loop",
            """
load("//:page.bzl", "page")
page(name="a", src="a.in", may_include=[":b"])
page(name="b", src="b.in", may_include=[":a"])
""",
        )
        for name in ("a", "b"):
            # Neither does include the other: being allowed to is enough.
            _ = (project.workspace / "loop" / f"{name}.in").write_text("text\n")
        result = project.run("timeout", "20", "bin/buck2", "build", "//loop:a")
        assert result.returncode not in (0, 124), result.stderr
        assert "cycle" in result.stderr.lower()


@pytest.mark.parametrize("script", ["bin/buck2", "bin/render", "bin/scan", "ship/ship"])
def test_shellcheck(script: str):
    _ = subprocess.run(["shellcheck", POC / "workspace" / script], check=True)
