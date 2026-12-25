"""The guide is an ordinary target, and finds what it includes during the build."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from os import environ
from pathlib import Path
from time import sleep

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

GUIDE = "root//guide:guide.md"
INDEX = "root//site:index.html"
DEPLOY = "root//ship:deploy.txt"
ROLLBACK = "root//ship:rollback.txt"

pytestmark = pytest.mark.skipif(
    "PATCHED_BUCK2" not in environ, reason="set PATCHED_BUCK2: see the README"
)

PAGES = """
load("//:page.bzl", "page")
[page(
    name = name,
    src = name + ".in",
    visibility = ["PUBLIC"],
    within_view = ["//..."],
) for name in {}]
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


def include(project: Project, target: str, page: str = "guide/guide.md.in"):
    _ = (project.workspace / page).write_text(f"{{{{include {target}}}}}\n")


def failure(project: Project, *args: str):
    result = project.run("timeout", "60", "bin/buck2", *args)
    assert result.returncode not in (0, 124), result.stderr
    return result.stderr


class DescribeAnOrdinaryTargetThatUsesTheGuide:
    def it_gets_the_included_text(self, project: Project):
        assert project.build(INDEX) == {DEPLOY, GUIDE, INDEX}
        assert project.output(INDEX) == "<p>To deploy, run:\n<p>ship deploy [--force]\n"

    def it_runs_nothing_when_nothing_changed(self, project: Project):
        _ = project.build(INDEX)
        assert project.build(INDEX) == set()

    def it_updates_when_the_included_text_changes(self, project: Project):
        _ = project.build(INDEX)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        assert project.build(INDEX) == {DEPLOY, GUIDE, INDEX}
        assert "[--dry-run]" in project.output(INDEX)

    def it_stops_where_nothing_changed(self, project: Project):
        _ = project.build(INDEX)
        edit(project, "ship/ship", "# The tool", "# A tool")
        assert project.build(INDEX) == {DEPLOY}

    def it_runs_nothing_when_only_the_visibility_of_an_include_changes(
        self, project: Project
    ):
        _ = project.build(INDEX)
        edit(project, "ship/BUCK", '"PUBLIC"', '"//guide:", "//site:"')
        assert project.build(INDEX) == set()

    def it_follows_a_changed_include(self, project: Project):
        _ = project.build(INDEX)
        include(project, "//ship:rollback.txt")
        assert project.build(INDEX) == {ROLLBACK, GUIDE, INDEX}
        assert project.output(INDEX) == "<p>ship rollback [--to VERSION]\n"

    def it_follows_includes_in_a_generated_page(self, project: Project):
        include(project, "//ship:all.in")
        text = "<p>ship deploy [--force]\n<p>ship rollback [--to VERSION]\n"
        assert project.output(INDEX) == text
        edit(project, "ship/ship", "echo deploy; ", "")
        assert project.output(INDEX) == "<p>ship rollback [--to VERSION]\n"


class WhenAnIncludedTargetIsDeleted:
    def it_builds_if_the_include_is_gone_too(self, project: Project):
        _ = project.build(INDEX)
        include(project, "//ship:rollback.txt")
        edit(project, "ship/BUCK", '"deploy", ', "")
        assert project.output(INDEX) == "<p>ship rollback [--to VERSION]\n"

    def it_fails_until_the_target_is_back(self, project: Project):
        _ = project.build(INDEX)
        edit(project, "ship/BUCK", '"deploy", ', "")
        stderr = failure(project, "build", INDEX)
        assert "Unknown target `deploy.txt`" in stderr
        assert "Error running dynamic analysis for `root//guide:guide.md" in stderr
        edit(project, "ship/BUCK", '"rollback"', '"deploy", "rollback"')
        assert "ship deploy" in project.output(INDEX)


class WhenThereIsACycle:
    def it_is_reported_for_a_page_that_includes_itself(self, project: Project):
        edit(project, "guide/BUCK", '"//ship/..."', '"//..."')
        include(project, "//guide:guide.md")
        assert "Dependency cycle detected" in failure(project, "build", INDEX)

    def it_is_reported_for_pages_that_include_each_other(self, project: Project):
        project.write_package("loop", PAGES.format(["a", "b"]))
        include(project, "//loop:b", "loop/a.in")
        include(project, "//loop:a", "loop/b.in")
        assert "Dependency cycle detected" in failure(project, "build", "//loop:a")

    def it_is_reported_through_a_genrule(self, project: Project):
        rule = 'genrule(name="g", out="g", cmd="cat $(location :a) > $OUT")'
        project.write_package("loop", PAGES.format(["a"]) + rule)
        include(project, "//loop:g", "loop/a.in")
        for target in ("//loop:a", "//loop:g"):
            assert "Dependency cycle detected" in failure(project, "build", target)

    def it_builds_once_the_cycle_is_broken(self, project: Project):
        rule = 'genrule(name="g", out="g", cmd="cat $(location :a) > $OUT")'
        project.write_package("loop", PAGES.format(["a"]) + rule)
        include(project, "//loop:g", "loop/a.in")
        _ = failure(project, "build", "//loop:g")
        include(project, "//ship:deploy.txt", "loop/a.in")
        assert project.output("//loop:g") == "ship deploy [--force]\n"


class DescribeTheBound:
    def it_must_be_set(self, project: Project):
        edit(project, "guide/BUCK", 'within_view = ["//ship/..."],', "")
        assert "so it must set `within_view`" in failure(project, "build", INDEX)

    def it_is_enforced(self, project: Project):
        project.write_package(
            "other", 'genrule(name="o", out="o", cmd="echo > $OUT", visibility=["PUBLIC"])'
        )
        include(project, "//other:o")
        stderr = failure(project, "build", INDEX)
        assert "`root//guide:guide.md` does not allow dependency `root//other:o`" in stderr

    def it_can_be_read_without_building(self, project: Project):
        out = project.buck2("targets", GUIDE, "--output-attribute", "within_view")
        assert "root//ship/..." in out
        assert not list(project.workspace.glob("buck-out/v2/**/guide.md"))

    def it_is_all_that_queries_know(self, project: Project):
        _ = project.build(INDEX)
        out = project.buck2("cquery", f"rdeps(//..., {DEPLOY})")
        assert "guide.md" not in out

    def it_is_not_in_the_target_hash(self, project: Project):
        """A tool that compares hashes would not see that the guide has changed."""
        ordinary = "root//site:ordinary"
        with (project.workspace / "site/BUCK").open("a") as file:
            _ = file.write(
                'genrule(name = "ordinary", out = "out", '
                'cmd = "cp $(location //ship:deploy.txt) $OUT")\n'
            )

        def hashes():
            args = ("--show-target-hash", "--target-hash-file-mode", "paths_and_contents")
            args += ("--target-hash-recursive", "true")
            out = project.buck2("targets", *args, DEPLOY, GUIDE, ordinary)
            return dict(line.split() for line in out.splitlines())

        before = hashes()
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        after = hashes()
        assert before[DEPLOY] != after[DEPLOY]
        assert before[ordinary] != after[ordinary]
        assert before[GUIDE] == after[GUIDE]


def it_respects_visibility(project: Project):
    edit(project, "ship/BUCK", '"PUBLIC"', '"//site:"')
    assert (
        "`root//ship:deploy.txt` is not visible to `root//guide:guide.md`"
        in failure(project, "build", INDEX)
    )


CONFIGS = """
constraint_setting(name = "color")
[constraint_value(name = c, constraint_setting = ":color", visibility = ["PUBLIC"])
 for c in ["red", "blue"]]
[platform(
    name = "on-" + c,
    constraint_values = [":" + c],
    deps = ["prelude//platforms:default"],
    visibility = ["PUBLIC"],
) for c in ["red", "blue"]]
"""

COLOR = """
genrule(
    name = "color.txt",
    out = "color.txt",
    cmd = select({
        "//cfg:red": "echo red > $OUT",
        "//cfg:blue": "echo blue > $OUT",
        "DEFAULT": "echo none > $OUT",
    }),
    visibility = ["PUBLIC"],
)
"""


class DescribeConfiguration:
    def it_is_passed_on_to_what_is_included(self, project: Project):
        project.write_package("cfg", CONFIGS)
        with (project.workspace / "ship/BUCK").open("a") as f:
            _ = f.write(COLOR)
        include(project, "//ship:color.txt")
        for color in ("red", "blue"):
            args = ("--target-platforms", f"//cfg:on-{color}")
            path = project.buck2("build", INDEX, *args, "--show-full-simple-output")
            assert Path(path.strip()).read_text() == f"<p>{color}\n"

    def it_reports_an_incompatible_include(self, project: Project):
        project.write_package("cfg", CONFIGS)
        with (project.workspace / "ship/BUCK").open("a") as f:
            only_red = 'target_compatible_with = ["//cfg:red"],\n    visibility'
            _ = f.write(COLOR.replace("visibility", only_red))
        include(project, "//ship:color.txt")
        assert "is incompatible" in failure(project, "build", INDEX)


def action_digests(project: Project):
    """The cache key of each action that ran, by category and identifier."""
    log = project.root / "events.json-lines"
    log.unlink(missing_ok=True)
    _ = project.buck2("build", INDEX, "--event-log", str(log))
    digests: dict[str, str] = {}
    for line in log.read_text().splitlines()[1:]:
        match json.loads(line):
            case {
                "Event": {
                    "data": {
                        "SpanEnd": {
                            "data": {
                                "ActionExecution": {
                                    "name": {"category": c, "identifier": i},
                                    "commands": [*_, {"details": {"command_kind": kind}}],
                                }
                            }
                        }
                    }
                }
            }:
                ((_, command),) = kind["command"].items()
                digests[f"{c} {i}".strip()] = command["action_digest"]
            case _:
                pass
    return digests


class DescribeCacheKeys:
    """Whether a shared cache, or a remote worker, could serve these actions."""

    def it_covers_the_included_text(self, project: Project):
        first = action_digests(project)
        edit(project, "ship/ship", "[--force]", "[--dry-run]")
        edited = action_digests(project)
        assert edited["render page"] != first["render page"]
        edit(project, "ship/ship", "[--dry-run]", "[--force]")
        assert action_digests(project)["render page"] == first["render page"]

    def it_is_the_same_under_a_new_daemon(self, project: Project):
        first = action_digests(project)
        _ = project.buck2("kill")
        assert action_digests(project) == first


class WhenAFileIsSavedDuringTheBuild:
    def it_finishes_anyway(self, project: Project):
        started, go = project.root / "started", project.root / "go"
        wait = f"touch {started}; until [ -e {go} ]; do sleep 0.1; done"
        edit(project, "ship/ship", "#!/bin/sh\n", f"#!/bin/sh\n{wait}\n")
        with ThreadPoolExecutor() as pool:
            built = pool.submit(project.build, INDEX)
            while not started.exists():
                assert not built.done(), built.result()
                sleep(0.1)
            _ = (project.workspace / "unrelated.txt").write_text("")
            _ = go.write_text("")
        assert built.result() == {DEPLOY, GUIDE, INDEX}
