"""What a script used last time is what its rule declares this time."""

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

GUIDE = "root//guide:guide.md"
DEPLOY = "root//ship:deploy.txt"
ROLLBACK = "root//ship:rollback.txt"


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


def rendered(project: Project):
    """Build the guide, and return when it was last rendered."""
    path = project.buck2("build", GUIDE, "--show-full-simple-output").strip()
    return Path(path).stat().st_mtime_ns


def settle(project: Project):
    """Build until the record is declared."""
    _ = project.build(GUIDE)
    _ = project.build(GUIDE)


class DescribeGuide:
    def it_builds_what_the_page_includes(self, project: Project):
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--force]\n"

    def it_runs_nothing_when_nothing_changed(self, project: Project):
        before = rendered(project)
        # Declaring what was found reruns the action, but not the script.
        assert project.build(GUIDE) == {GUIDE}
        assert project.build(GUIDE) == set()
        assert rendered(project) == before

    def it_updates_when_the_included_text_changes(self, project: Project):
        settle(project)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.build(GUIDE) == {DEPLOY, GUIDE}
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--dry-run]\n"

    def it_updates_even_before_the_record_is_declared(self, project: Project):
        _ = project.build(GUIDE)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--dry-run]\n"

    def it_is_not_rendered_again_when_the_included_text_is_the_same(
        self, project: Project
    ):
        settle(project)
        edit(project, "ship/ship", "# The tool", "# A tool")
        assert project.build(GUIDE) == {DEPLOY}

    def it_follows_a_changed_include(self, project: Project):
        settle(project)
        include(project, ROLLBACK)
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"
        settle(project)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.build(GUIDE) == {ROLLBACK}

    def it_is_visible_to_queries(self, project: Project):
        settle(project)
        found = project.buck2("uquery", f"rdeps(//..., {DEPLOY})").split()
        assert GUIDE in found

    def it_remembers_across_daemons(self, project: Project):
        before = rendered(project)
        _ = project.buck2("kill")
        assert rendered(project) == before


def delete_records(project: Project):
    for record in (project.workspace / "buck-out/redo-records").iterdir():
        record.unlink()


class WhenTheRecordsAreDeleted:
    def it_records_again(self, project: Project):
        settle(project)
        delete_records(project)
        settle(project)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--dry-run]\n"


class WhenARecordedTargetIsDeleted:
    def it_fails_until_the_records_are_deleted(self, project: Project):
        settle(project)
        include(project, ROLLBACK)
        edit(project, "ship/BUCK", '"deploy", ', "")
        assert project.run("bin/buck2", "build", GUIDE).returncode != 0
        delete_records(project)
        assert project.output(GUIDE) == "ship rollback [--to VERSION]\n"


@pytest.mark.parametrize("script", ["bin/buck2", "bin/redo", "guide/render", "ship/ship"])
def test_shellcheck(script: str):
    _ = subprocess.run(["shellcheck", POC / "workspace" / script], check=True)
