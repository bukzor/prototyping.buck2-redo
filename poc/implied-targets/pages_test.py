"""The pages of a package are implied by its files, and find what they include."""

import re
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

INDEX = "//site:index.html"
DEPLOY = "//ship:deploy.txt"
ROLLBACK = "//ship:rollback.txt"

SCAN_GUIDE = "//guide:pages scan guide.md"
RENDER_GUIDE = "//guide:pages render guide.md"
SCAN_INTRO = "//guide:pages scan intro.md"
RENDER_INTRO = "//guide:pages render intro.md"
SCAN_SUPPORT = "//ship:pages scan support.md"
RENDER_SUPPORT = "//ship:pages render support.md"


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
    """Build the target, and return what ran: "LABEL", or "LABEL scan|render PAGE"."""
    log = project.root / "events.json-lines"
    log.unlink(missing_ok=True)
    _ = project.buck2("build", target, "--event-log", str(log))
    ran: set[str] = set()
    for line in project.buck2("log", "what-ran", str(log)).splitlines():
        found = re.fullmatch(r"root(\S+) \(\S+\) \((.*)\)", line.split("\t")[1])
        assert found, line
        ran.add(f"{found[1]} {found[2]}".removesuffix(" genrule"))
    return ran


def failure(project: Project, *args: str):
    """What buck2 prints when it fails. It must not hang."""
    result = project.run("timeout", "60", "bin/buck2", *args)
    assert result.returncode not in (0, 124), result.stderr
    return result.stderr


def uquery(project: Project, query: str):
    out = project.buck2("uquery", query).split()
    return {label.removeprefix("root") for label in out if label.startswith("root//")}


class DescribeAnOrdinaryTargetThatUsesOnePage:
    def it_builds_only_what_that_page_includes(self, project: Project):
        assert build(project) == {
            *(SCAN_GUIDE, SCAN_INTRO, SCAN_SUPPORT, DEPLOY),
            *(RENDER_GUIDE, RENDER_INTRO, RENDER_SUPPORT, INDEX),
        }
        assert project.output(INDEX).splitlines() == [
            "<p>Ship puts your work in front of users.",
            "<p>To deploy, run:",
            "<p>ship deploy [--force]",
            "<p>For help, ask the ship team.",
        ]

    def it_runs_nothing_when_nothing_changed(self, project: Project):
        _ = build(project)
        assert build(project) == set()

    def it_ignores_a_change_to_a_page_it_does_not_use(self, project: Project):
        _ = build(project)
        write(project, "guide/undo.md.in", "{{include //no:such.txt}}")
        assert build(project) == set()


def it_builds_every_page_when_asked_for_the_whole_package(project: Project):
    ran = build(project, "//guide:pages")
    assert {RENDER_GUIDE, RENDER_INTRO, "//guide:pages render undo.md"} <= ran


class WhenAFileIsEdited:
    def it_reruns_only_what_uses_the_text(self, project: Project):
        _ = build(project)
        write(project, "guide/intro.md.in", "Ship is quick.")
        assert build(project) == {SCAN_INTRO, RENDER_INTRO, RENDER_GUIDE, INDEX}
        assert "<p>Ship is quick.\n" in project.output(INDEX)

    def it_reruns_across_packages(self, project: Project):
        _ = build(project)
        write(project, "ship/support.md.in", "Good luck.")
        assert build(project) == {SCAN_SUPPORT, RENDER_SUPPORT, RENDER_GUIDE, INDEX}

    def it_stops_where_the_output_is_the_same(self, project: Project):
        _ = build(project)
        edit(project, "ship/ship", "# The tool", "# A tool")
        assert build(project) == {DEPLOY}

    def it_follows_a_changed_include(self, project: Project):
        _ = build(project)
        write(project, "guide/guide.md.in", "{{include undo.md}}")
        assert build(project) == {
            *(SCAN_GUIDE, "//guide:pages scan undo.md", ROLLBACK),
            *("//guide:pages render undo.md", RENDER_GUIDE, INDEX),
        }
        assert "<p>ship rollback [--to VERSION]\n" in project.output(INDEX)


def it_follows_includes_in_a_generated_page(project: Project):
    generated = 'genrule(name="all.in", srcs=["//ship:ship"], out="all.in", cmd="{}")'
    cmd = "$SRCS commands | sed 's#.*#{{include //ship:&.txt}}#' > $OUT"
    edit(project, "guide/BUCK", 'glob(["**/*.in"])', 'glob(["**/*.in"]) + [":all.in"]')
    edit(project, "guide/BUCK", "pages(\n", generated.format(cmd) + "\npages(\n")
    with (project.workspace / "ship/BUCK").open("a") as f:
        _ = f.write('export_file(name="ship", visibility=["PUBLIC"])')
    page = "//guide:pages[all]"
    help_text = "ship deploy [--force]\nship rollback [--to VERSION]\n"
    assert project.output(page) == help_text
    edit(project, "ship/ship", "echo deploy; ", "")
    assert project.output(page) == "ship rollback [--to VERSION]\n"


class WhenAFileIsAdded:
    def it_can_be_included_with_no_edit_to_a_BUCK_file(self, project: Project):
        _ = build(project)
        write(project, "guide/sub/new.md.in", "{{include //ship:rollback.txt}}")
        write(project, "guide/intro.md.in", "{{include sub/new.md}}")
        assert build(project) == {
            *(SCAN_INTRO, "//guide:pages scan sub/new.md", ROLLBACK),
            *("//guide:pages render sub/new.md", RENDER_INTRO, RENDER_GUIDE, INDEX),
        }
        assert "<p>ship rollback [--to VERSION]\n" in project.output(INDEX)

    def it_runs_nothing_until_then(self, project: Project):
        _ = build(project)
        write(project, "guide/new.md.in", "new")
        write(project, "ship/new.md.in", "new")
        assert build(project) == set()


def it_fails_while_a_deleted_page_is_still_included(project: Project):
    _ = build(project)
    intro = project.workspace / "guide/intro.md.in"
    text = intro.read_text()
    intro.unlink()
    stderr = failure(project, "build", INDEX)
    assert "guide.md includes intro.md, which is not a page here, nor in deps" in stderr
    _ = intro.write_text(text)
    assert build(project) == set()
    intro.unlink()
    write(project, "guide/guide.md.in", "no includes")
    assert project.output(INDEX) == "<p>no includes\n"


def it_leaves_out_a_directory_with_its_own_BUCK_file(project: Project):
    write(project, "guide/sub/new.md.in", "new")
    write(project, "guide/guide.md.in", "{{include sub/new.md}}")
    assert project.output(INDEX) == "<p>new\n"
    write(project, "guide/sub/BUCK")
    stderr = failure(project, "build", INDEX)
    assert "guide.md includes sub/new.md, which is not a page here" in stderr


class DescribeTheBound:
    def it_is_enforced(self, project: Project):
        edit(project, "guide/BUCK", '"//ship:deploy.txt", ', "")
        stderr = failure(project, "build", INDEX)
        assert (
            "guide.md includes //ship:deploy.txt, which is not a page here, nor in deps"
            in stderr
        )

    def it_is_what_queries_see(self, project: Project):
        """Before anything is built, and whether or not a page includes it."""
        scripts = {"//:bin/render", "//:bin/scan"}
        users = {"//guide:pages", INDEX}
        assert uquery(project, f"deps({INDEX})") == {
            *(*scripts, *users, "//ship:pages", DEPLOY, ROLLBACK)
        }
        assert uquery(project, f"rdeps(//..., {ROLLBACK})") == {*users, ROLLBACK}
        unused = "rdeps(//..., owner(guide/undo.md.in))"
        assert uquery(project, unused) == users


GENRULE = """
genrule(name="{}", out="out", cmd="cat $(location {}) > $OUT", visibility=["PUBLIC"])
"""
PAGES = """
load("//:pages.bzl", "pages")
pages(name="{}", srcs=glob(["{}"]), deps={}, visibility=["PUBLIC"])
"""


class WhenThereIsACycle:
    def it_is_reported_for_pages_that_include_each_other(self, project: Project):
        write(project, "guide/intro.md.in", "{{include undo.md}}")
        write(project, "guide/undo.md.in", "{{include intro.md}}")
        assert "Dependency cycle detected" in failure(project, "build", INDEX)
        write(project, "guide/undo.md.in", "fixed")
        assert "<p>fixed\n" in project.output(INDEX)

    def it_is_reported_for_a_page_that_includes_itself(self, project: Project):
        write(project, "guide/intro.md.in", "{{include intro.md}}")
        assert "Dependency cycle detected" in failure(project, "build", INDEX)


class WhenOnlyTheTargetsFormACycle:
    """No page includes itself, even indirectly, but buck2 refuses."""

    def it_fails_for_two_packages_that_use_each_other(self, project: Project):
        write(project, "a/top.in", "{{include //b:pages[middle]}}")
        write(project, "b/middle.in", "{{include //a:pages[bottom]}}")
        write(project, "a/bottom.in", "text")
        write(project, "a/BUCK", PAGES.format("pages", "*.in", ["//b:pages"]))
        write(project, "b/BUCK", PAGES.format("pages", "*.in", ["//a:pages"]))
        stderr = failure(project, "build", "//a:pages[top]")
        assert "Error looking up configured node" in stderr
        assert "Dependency cycle detected" in stderr

    def it_works_as_one_target_over_both_directories(self, project: Project):
        write(project, "ab/a/top.in", "{{include b/middle}}")
        write(project, "ab/b/middle.in", "{{include a/bottom}}")
        write(project, "ab/a/bottom.in", "text")
        write(project, "ab/BUCK", PAGES.format("pages", "**/*.in", []))
        assert project.output("//ab:pages[a/top]") == "text\n"

    def it_fails_when_a_genrule_is_between_two_pages(self, project: Project):
        write(project, "a/top.in", "{{include //a:g}}")
        write(project, "a/bottom.in", "text")
        both = PAGES.format("pages", "*.in", [":g"])
        write(project, "a/BUCK", both, GENRULE.format("g", ":pages[bottom]"))
        stderr = failure(project, "build", "//a:pages[top]")
        assert "Error looking up configured node" in stderr
        assert "Dependency cycle detected" in stderr

    def it_works_with_the_pages_split_around_the_genrule(self, project: Project):
        write(project, "a/top.in", "{{include //a:g}}")
        write(project, "a/bottom.in", "text")
        write(
            project,
            "a/BUCK",
            PAGES.format("before", "bottom.in", []),
            GENRULE.format("g", ":before[bottom]"),
            PAGES.format("after", "top.in", [":g"]),
        )
        assert project.output("//a:after[top]") == "text\n"


@pytest.mark.parametrize("script", ["bin/buck2", "bin/render", "bin/scan", "ship/ship"])
def test_shellcheck(script: str):
    _ = subprocess.run(["shellcheck", POC / "workspace" / script], check=True)
