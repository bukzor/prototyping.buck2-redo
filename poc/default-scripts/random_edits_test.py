"""After each of many random edits, the outputs are what a clean build would make."""

from collections.abc import Mapping
from pathlib import Path
from random import Random

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

STEPS = 10
SEED = 2766  # of its builds, two should fail: one for a cycle, one for a missing source
STEMS = ["a", "b", "c", "d"]

BUCK = """
load("//:redo.bzl", "redo")
redo(name = "redo", srcs = glob(["**"], exclude = ["BUCK"]), goals = ["prog"])
"""
# Each word of its source says what to do next.
SCRIPT = """
redo-ifchange {src}
for word in $(cat {src}); do
  case $word in
    *.x|*.y) redo-ifchange $word; cat $word ;;
    *) echo $word ;;
  esac
done
"""
SCRIPTS = {
    "prog.do": SCRIPT.format(src="prog.src"),
    "default.x.do": SCRIPT.format(src="$2.src"),
    "default.y.do": "redo-ifchange $2.x; echo y-of; cat $2.x",
}
COMMANDS = {
    "bxl": ("bxl", "//redo.bxl:main", "--", "--path", "random/prog"),
    "rounds": ("build", "//random:redo[prog]", "--show-full-simple-output"),
}

type Files = Mapping[str, str]


def expected(files: Files, name: str, asking: tuple[str, ...] = ()) -> list[str] | None:
    """The words that the output should hold, or None if it cannot be built."""
    stem, _, kind = name.partition(".")
    if name in asking:
        return None
    if kind and f"{name}.do" in files:
        return ["special"]
    asking = (*asking, name)
    if kind == "y":
        text = expected(files, f"{stem}.x", asking)
        return None if text is None else ["y-of", *text]
    if f"{stem}.src" not in files:
        return None
    words: list[str] = []
    for word in files[f"{stem}.src"].split():
        text = expected(files, word, asking) if "." in word else [word]
        if text is None:
            return None
        words += text
    return words


def new_source(random: Random, stem: str) -> str:
    """Mostly asks for later stems, but may make a cycle."""
    cycle = random.random() < 0.1
    others = STEMS if stem == "prog" or cycle else STEMS[STEMS.index(stem) + 1 :]
    return " ".join(random.sample(["one", "two", *(s + k for s in others for k in (".x", ".y"))], 2))


def edited(random: Random, files: Files) -> Files:
    stem = random.choice(STEMS)
    roll = random.random()
    if roll < 0.2:  # a script for one name, where the default was used until now
        path, text = f"{stem}.x.do", "echo special"
    elif roll < 0.3:
        path, text = f"{stem}.src", "one"
    else:
        stem = random.choice([*STEMS, "prog"])
        return {**files, f"{stem}.src": new_source(random, stem)}
    if path in files:
        return {name: old for name, old in files.items() if name != path}
    return {**files, path: text}


def write(package: Path, files: Files):
    for path in package.iterdir():
        if path.name not in files and path.name != "BUCK":
            path.unlink()
    for name, text in files.items():
        _ = (package / name).write_text(text + "\n")


def check(project: Project, approach: str, files: Files):
    result = project.run("timeout", "60", "bin/buck2", *COMMANDS[approach])
    words = expected(files, "prog")
    assert (result.returncode == 0) == (words is not None), (files, result.stderr)
    if words is not None:
        assert Path(result.stdout.strip()).read_text().split() == words, files


@pytest.mark.parametrize("approach", COMMANDS)
def test_random_edits(approach: str, tmp_path: Path):
    random = Random(SEED)
    files: Files = {**SCRIPTS, **{f"{s}.src": new_source(random, s) for s in [*STEMS, "prog"]}}
    with copy_project(POC, tmp_path) as project:
        project.write_package("random", BUCK)
        previous = files
        for step in range(STEPS):
            write(project.workspace / "random", files)
            check(project, approach, files)
            if step == STEPS // 2:
                _ = project.buck2("kill")
            undo = random.random() < 0.2
            previous, files = files, previous if undo else edited(random, files)
