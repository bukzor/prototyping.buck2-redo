"""Scripts ask for files that no BUCK file names, and `default.*.do` makes them."""

import re
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

# What each approach is asked to build, for an output NAME of the scripts in a package.
APPROACHES: dict[str, Callable[[str, str], list[str]]] = {
    "bxl": lambda package, name: ["--path", f"{package}/{name}"],
    "rounds": lambda package, name: [f"//{package}:redo[{name}]"],
}
COMMANDS = {
    "bxl": (["bxl", "//redo.bxl:main"], ["--"]),
    "rounds": (["build", "--show-full-simple-output"], []),
}

COMPILE = "redo-ifchange $2.c; echo object; cat $2.c"
LINK = "redo-ifchange foo.o; cat foo.o"


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    with copy_project(POC, tmp_path) as project:
        yield project


@pytest.fixture(params=APPROACHES)
def redo(request: pytest.FixtureRequest, project: Project):
    return Redo(project, request.param)


class Redo:
    """One of the approaches, and a package `p` of scripts for it."""

    def __init__(self, project: Project, approach: str):
        self.project = project
        self.approach = approach

    def write(self, files: Mapping[str, str], goals: list[str] = ["prog"]):
        listed = ", ".join(f'"{goal}"' for goal in goals)
        self.project.write_package(
            "p",
            'load("//:redo.bzl", "redo")\n'
            + f'redo(name = "redo", srcs = glob(["*"], exclude = ["BUCK"]), goals = [{listed}])\n',
        )
        for name, text in files.items():
            _ = (self.project.workspace / "p" / name).write_text(text + "\n")

    def run(self, *names: str, package: str = "p"):
        """Build the outputs. Returns the result, and the attempts that ran."""
        log = self.project.root / "events.json-lines"
        log.unlink(missing_ok=True)
        wanted = [arg for name in names for arg in APPROACHES[self.approach](package, name)]
        before, after = COMMANDS[self.approach]
        result = self.project.run(
            *("timeout", "60", "bin/buck2", *before, "--event-log", str(log), *after, *wanted)
        )
        return result, ran(self.project, log)

    def build(self, *names: str, package: str = "p"):
        """The text of each output, by file name, and the attempts that ran."""
        result, attempts = self.run(*names, package=package)
        assert result.returncode == 0, result.stderr
        paths = map(Path, result.stdout.splitlines())
        return {path.name: path.read_text() for path in paths}, attempts

    def failure(self, *names: str):
        """What buck2 prints when the build fails. It must not hang."""
        result, _ = self.run(*names)
        assert result.returncode not in (0, 124), result.stderr
        return result.stderr


def ran(project: Project, log: Path) -> list[str]:
    """What ran: "NAME given N" for a script that had been given N files, or else a label."""
    found: list[str] = []
    for line in project.buck2("log", "what-ran", str(log)).splitlines():
        _, action, executor, *_ = line.split("\t")
        script = re.search(r"\(redo [^ ]*/([^ /]+ given \d+)\)", action)
        if executor != "dep_file":  # it was skipped: no change to a source that it used
            found.append(script[1] if script else action.split(" ")[0])
    return sorted(found)


GUIDE = """\
Ship puts your work in front of users.
ship deploy [--force]
ship rollback [--to VERSION]
"""


class DescribeDefaultScripts:
    def it_makes_the_guide(self, redo: Redo):
        texts, attempts = redo.build("guide.md", "summary.md", package="guide")
        assert texts == {
            "guide.md": GUIDE,
            "summary.md": "deploy: 3 words\nrollback: 4 words\n",
        }
        assert attempts.count("deploy.txt given 0") == 1

    def it_shares_what_two_scripts_ask_for(self, redo: Redo):
        redo.write(
            {"default.o.do": COMPILE, "foo.c": "foo", "a.do": LINK, "b.do": LINK},
            goals=["a", "b"],
        )
        texts, attempts = redo.build("a", "b")
        assert texts == {"a": "object\nfoo\n", "b": "object\nfoo\n"}
        assert attempts == sorted(
            ["foo.o given 0", *(f"{name} given {n}" for name in "ab" for n in (0, 1))]
        )

    def it_makes_the_source_of_what_was_asked_for(self, redo: Redo):
        redo.write(
            {
                "default.o.do": COMPILE,
                "default.c.do": "redo-ifchange $2.y; echo generated; cat $2.y",
                "foo.y": "foo",
                "prog.do": LINK,
            }
        )
        assert redo.build("prog")[0] == {"prog": "object\ngenerated\nfoo\n"}

    def it_makes_names_that_are_in_a_built_file(self, redo: Redo):
        redo.write(
            {
                "default.o.do": "echo $2",
                "list.do": "echo foo.o; echo bar.o",
                "prog.do": "redo-ifchange list; xargs redo-ifchange < list; xargs cat < list",
            }
        )
        assert redo.build("prog")[0] == {"prog": "foo\nbar\n"}

    def it_prefers_the_script_with_the_longest_match(self, redo: Redo):
        redo.write(
            {
                "a.x.y.do": "echo own",
                "default.x.y.do": "echo xy $1 $2",
                "default.y.do": "echo y $1 $2",
                "default.do": "echo any $1 $2",
                "prog.do": "redo-ifchange a.x.y b.x.y c.z.y d; cat a.x.y b.x.y c.z.y d",
            }
        )
        assert redo.build("prog")[0] == {"prog": "own\nxy b.x.y b\ny c.z.y c.z\nany d d\n"}


class DescribeRebuilds:
    FILES = {
        "default.o.do": COMPILE,
        "foo.c": "foo",
        "bar.c": "bar",
        "prog.do": "redo-ifchange foo.o bar.o; cat foo.o bar.o",
        "other.do": LINK,
    }

    @pytest.fixture
    def built(self, redo: Redo):
        redo.write(self.FILES, goals=["prog", "other"])
        _ = redo.build("prog", "other")
        return redo

    def it_runs_nothing_when_nothing_changed(self, built: Redo):
        assert built.build("prog", "other")[1] == []

    def it_reruns_only_what_used_the_edited_file(self, built: Redo):
        built.write({"bar.c": "edited"}, goals=["prog", "other"])
        texts, attempts = built.build("prog", "other")
        assert texts == {
            "prog": "object\nfoo\nobject\nedited\n",
            "other": "object\nfoo\n",
        }
        assert attempts == ["bar.o given 0", "prog given 2"]

    def it_makes_a_file_that_an_edit_asks_for(self, built: Redo):
        built.write({"other.do": "redo-ifchange bar.o; cat bar.o"}, goals=["prog", "other"])
        texts, attempts = built.build("prog", "other")
        assert texts["other"] == "object\nbar\n"
        assert attempts == ["other given 0", "other given 1"]

    def it_notices_a_new_script_for_one_name(self, built: Redo):
        built.write({"foo.o.do": "echo special"}, goals=["prog", "other"])
        assert built.build("other")[0] == {"other": "special\n"}


class DescribeFailures:
    def it_names_the_scripts_in_a_cycle(self, redo: Redo):
        redo.write(
            {
                "default.x.do": "redo-ifchange $2.y",
                "default.y.do": "redo-ifchange $2.x",
                "prog.do": "redo-ifchange a.x",
            }
        )
        assert "wait for each other: p/a.x -> p/a.y -> p/a.x" in redo.failure("prog")

    def it_names_what_no_script_makes(self, redo: Redo):
        redo.write({"prog.do": "redo-ifchange nope.x"})
        assert "p/nope.x" in redo.failure("prog")

    def it_shows_what_a_failed_script_printed(self, redo: Redo):
        redo.write({"default.x.do": "echo >&2 oh no; exit 3", "prog.do": "redo-ifchange a.x"})
        assert "oh no" in redo.failure("prog")

    def it_stops_the_other_goals_only_in_rounds(self, redo: Redo):
        redo.write(
            {"default.o.do": "echo $2", "prog.do": LINK, "bad.do": "exit 3"},
            goals=["prog", "bad"],
        )
        result, _ = redo.run("prog")
        assert (result.returncode == 0) == (redo.approach == "bxl")


class DescribeOrdinaryTargets:
    HTML = "//site:deploy.html"

    def it_can_use_a_goal(self, project: Project):
        html = "".join(f"<p>{line}\n" for line in GUIDE.splitlines())
        assert project.output("//site:index.html") == html

    def it_can_use_a_file_that_scripts_asked_for(self, project: Project):
        assert project.output(self.HTML) == "<pre>ship deploy [--force]\n"

    def it_reruns_only_if_that_file_changed(self, project: Project):
        _ = project.build(self.HTML)
        ship = project.workspace / "guide/ship"
        text = ship.read_text()
        _ = ship.write_text(text.replace("VERSION", "TAG"))
        assert f"root{self.HTML}" not in project.build(self.HTML)
        _ = ship.write_text(text.replace("--force", "--now"))
        assert f"root{self.HTML}" in project.build(self.HTML)

    def it_cannot_use_a_file_that_no_script_asked_for(self, project: Project):
        project.write_package(
            "p",
            'load("//:redo.bzl", "pick")\n'
            + 'pick(name = "nope", output = "nope.txt", redo = "//guide:redo")\n',
        )
        result = project.run("bin/buck2", "build", "//p:nope")
        assert result.returncode != 0
        assert "no script asked for guide/nope.txt" in result.stderr


class DescribeOtherPackages:
    @pytest.fixture
    def bxl(self, project: Project):
        """Packages p and q use each other, and neither says so."""
        q = 'load("//:redo.bzl", "redo")\nredo(name = "redo", srcs = glob(["*.do"]))\n'
        project.write_package(
            "q", q + 'genrule(name = "plain", out = "o", cmd = "echo plain > $OUT")\n'
        )
        _ = (project.workspace / "q/default.x.do").write_text(
            "redo-ifchange ../p/$2.y; cat ../p/$2.y\n"
        )
        redo = Redo(project, "bxl")
        redo.write(
            {
                "default.y.do": "echo $2",
                "prog.do": "redo-ifchange ../q/a.x ../q/plain; cat ../q/a.x ../q/plain",
            }
        )
        return redo

    def it_finds_them_from_bxl(self, bxl: Redo):
        assert bxl.build("prog")[0] == {"prog": "a\nplain\n"}

    def it_needs_deps_in_an_ordinary_target(self, bxl: Redo):
        assert "not in deps" in Redo(bxl.project, "rounds").failure("prog")
