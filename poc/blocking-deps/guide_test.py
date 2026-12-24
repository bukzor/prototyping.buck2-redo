"""What happens when an action builds a dependency that it did not declare."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

GUIDE = "root//guide:guide.md"
DEPLOY = "root//ship:deploy.txt"


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    with copy_project(POC, tmp_path) as project:
        yield project


def add_flag(project: Project):
    """Change what `ship deploy --help` says."""
    ship = project.workspace / "ship/ship"
    _ = ship.write_text(ship.read_text().replace("[--force]", "[--force] [--dry-run]"))


class DescribeGuide:
    def it_builds_what_the_page_includes(self, project: Project):
        assert project.output(GUIDE) == "To deploy, run:\nship deploy [--force]\n"

    def it_shares_that_work_with_other_builds(self, project: Project):
        _ = project.build(GUIDE)
        assert project.build(DEPLOY) == set()

    def it_goes_stale_when_the_included_text_changes(self, project: Project):
        before = project.output(GUIDE)
        add_flag(project)
        assert project.output(DEPLOY) == "ship deploy [--force] [--dry-run]\n"
        assert project.output(GUIDE) == before


class DescribeNestedBuild:
    def it_is_refused_if_its_config_differs(self, project: Project):
        project.write_package(
            "probe",
            f"""genrule(
                name="probe",
                out="o",
                cmd="bin/buck2 build {DEPLOY} -c any.key=value > $OUT",
                repo_relative_root=True,
            )""",
        )
        result = project.run("bin/buck2", "build", "//probe:probe")
        assert result.returncode != 0
        assert "Recursive invocation of Buck, with a different state" in result.stderr
