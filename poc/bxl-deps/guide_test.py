"""A BXL script finds what a page includes, and buck2 tracks it."""

import subprocess
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import sleep

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

PAGE = "guide/guide.md.in"
SCRIPT = "//page.bxl:main"
DEPLOY = "root//ship:deploy.txt"
ROLLBACK = "root//ship:rollback.txt"

# The hash is there to change the command, and so rerun it, when the page changes.
SITE = """
genrule(
    name = "index",
    out = "index",
    cmd = "cat {} > $OUT # {}".format(
        read_config("page", "path"),
        read_config("page", "sha256"),
    ),
    repo_relative_root = True,
)
"""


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
    _ = (project.workspace / PAGE).write_text(f"{{{{include {target}}}}}\n")


def script(project: Project, *options: str):
    """The path of the rendered guide."""
    return project.buck2("bxl", SCRIPT, *options, "--", "--page", PAGE).strip()


def render(project: Project) -> tuple[str, list[str]]:
    """The rendered guide, and what ran, such as "scan page"."""
    log = project.root / "events.json-lines"
    log.unlink(missing_ok=True)
    path = script(project, "--event-log", str(log))
    ran = project.buck2("log", "what-ran", str(log)).splitlines()
    text = (project.workspace / path).read_text()
    return text, [line.split("\t")[1] for line in ran]


def targets(ran: list[str]):
    """The ordinary targets among what ran."""
    return {what.split(" ")[0] for what in ran if ".bxl:" not in what}


def failure(project: Project):
    result = project.run(
        "timeout", "20", "bin/buck2", "bxl", SCRIPT, "--", "--page", PAGE
    )
    assert result.returncode not in (0, 124), result.stderr
    return result.stderr


class DescribePage:
    def it_builds_only_what_it_includes(self, project: Project):
        text, ran = render(project)
        assert text == "To deploy, run:\nship deploy [--force]\n"
        assert targets(ran) == {DEPLOY}

    def it_runs_nothing_when_nothing_changed(self, project: Project):
        _ = render(project)
        _, ran = render(project)
        assert ran == []

    def it_updates_when_the_included_text_changes(self, project: Project):
        _ = render(project)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        text, _ = render(project)
        assert text == "To deploy, run:\nship deploy [--dry-run]\n"

    def it_is_not_rendered_again_when_the_included_text_is_the_same(
        self, project: Project
    ):
        _ = render(project)
        edit(project, "ship/ship", "# The tool", "# A tool")
        _, ran = render(project)
        assert targets(ran) == {DEPLOY}
        assert len(ran) == 1

    def it_is_rendered_again_when_the_renderer_changes(self, project: Project):
        _ = render(project)
        edit(project, "bin/render", "'%s\\n'", "'> %s\\n'")
        text, _ = render(project)
        assert text == "> To deploy, run:\n> ship deploy [--force]\n"

    def it_follows_a_changed_include(self, project: Project):
        _ = render(project)
        include(project, "//ship:rollback.txt")
        text, ran = render(project)
        assert text == "ship rollback [--to VERSION]\n"
        assert targets(ran) == {ROLLBACK}

    def it_forgets_an_include_that_no_longer_exists(self, project: Project):
        _ = render(project)
        include(project, "//ship:rollback.txt")
        edit(project, "ship/BUCK", '"deploy", ', "")
        text, _ = render(project)
        assert text == "ship rollback [--to VERSION]\n"

    def it_follows_includes_in_a_generated_page(self, project: Project):
        include(project, "//ship:all.in")
        text, _ = render(project)
        assert text == "ship deploy [--force]\nship rollback [--to VERSION]\n"
        edit(project, "ship/ship", "echo deploy; ", "")
        text, _ = render(project)
        assert text == "ship rollback [--to VERSION]\n"

    def it_reports_a_cycle(self, project: Project):
        project.write_package(
            "loop", 'export_file(name="a.in")\nexport_file(name="b.in")\n'
        )
        for name, other in ("ab", "ba"):
            page = project.workspace / f"loop/{name}.in"
            _ = page.write_text(f"{{{{include //loop:{other}.in}}}}\n")
        include(project, "//loop:a.in")
        stderr = failure(project)
        assert "cycle: //loop:a.in -> //loop:b.in -> //loop:a.in" in stderr

    def it_reports_an_include_that_does_not_exist(self, project: Project):
        include(project, "//ship:typo.txt")
        assert "Unknown target `typo.txt`" in failure(project)


class WhenAFileIsSavedDuringTheBuild:
    def it_finishes_anyway(self, project: Project):
        started, go = project.root / "started", project.root / "go"
        wait = f"touch {started}; until [ -e {go} ]; do sleep 0.1; done"
        edit(project, "ship/ship", "#!/bin/sh\n", f"#!/bin/sh\n{wait}\n")
        with ThreadPoolExecutor() as pool:
            rendered = pool.submit(render, project)
            while not started.exists():
                assert not rendered.done(), rendered.result()
                sleep(0.1)
            _ = (project.workspace / "unrelated.txt").write_text("")
            _ = go.write_text("")
        text, _ = rendered.result()
        assert text == "To deploy, run:\nship deploy [--force]\n"


class DescribeAnOrdinaryTarget:
    def it_cannot_load_the_script(self, project: Project):
        project.write_package("site", 'load("//page.bxl", "main")\n')
        result = project.run("bin/buck2", "build", "//site:")
        assert "Bxl loads are not allowed" in result.stderr

    def it_can_be_told_where_the_page_is(self, project: Project):
        project.write_package("site", SITE)

        def build_site():
            path = script(project)
            digest = sha256((project.workspace / path).read_bytes()).hexdigest()
            page = ("-c", f"page.path={path}", "-c", f"page.sha256={digest}")
            ran = project.build("//site:index", *page)
            out = project.buck2(
                "build", "//site:index", *page, "--show-full-simple-output"
            )
            return Path(out.strip()).read_text(), ran

        text = "To deploy, run:\nship deploy [--force]\n"
        assert build_site() == (text, {"root//site:index"})
        assert build_site() == (text, set())
        edit(project, "ship/ship", "--force", "--dry-run")
        text = text.replace("--force", "--dry-run")
        assert build_site() == (text, {"root//site:index"})


@pytest.mark.parametrize("path", ["bin/buck2", "bin/render", "bin/scan", "ship/ship"])
def test_shellcheck(path: str):
    _ = subprocess.run(["shellcheck", POC / "workspace" / path], check=True)
