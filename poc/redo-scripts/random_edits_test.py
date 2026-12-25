"""After each of many random edits, the output is what a clean build would make."""

from collections.abc import Mapping
from pathlib import Path
from random import Random

from project import Project, copy_project

POC = Path(__file__).parent

SCRIPTS = 5
STEPS = 12
PAGES = ["p.md", "q.md", "r.md"]

BUCK = """
load("//:redo.bzl", "redo")
redo(name = "redo", srcs = glob(["**"], exclude = ["BUCK"]))
"""
# Each word of its source says what to do next. It is careless about failed requests.
SCRIPT = """
redo-ifchange {k}.src
for word in $(cat {k}.src); do
  case $word in
    count) ls | wc -l ;;
    each) for f in *.md; do redo-ifchange $f || :; cat $f || echo lost; done ;;
    *.md) redo-ifchange $word; cat $word ;;
    [0-9]) redo-ifchange $word || :; cat $word || echo lost ;;
    *) echo $word ;;
  esac
done
"""

type Files = Mapping[str, str]


def expected(files: Files, k: int = 0) -> list[str] | None:
    """The words that script k should print, or None if it should fail."""
    words: list[str] = []
    for word in files[f"{k}.src"].split():
        if word == "count":
            words.append(str(len(files) + SCRIPTS - 1))
        elif word == "each":
            words += [files[page] for page in PAGES if page in files] or ["lost"]
        elif word.isdigit():
            text = expected(files, int(word))
            if text is None:
                return None
            words += text
        elif word not in PAGES:
            words.append(word)
        elif word in files:
            words.append(files[word])
        else:
            return None
    return words


def new_source(random: Random, k: int) -> str:
    others = [str(j) for j in range(k + 1, SCRIPTS)]
    words = ["count", "each", "word", *PAGES, *others, *others]
    return " ".join(random.sample(words, 3))


def edited(random: Random, files: Files) -> Files:
    if random.random() < 0.5:
        k = random.randrange(SCRIPTS)
        return {**files, f"{k}.src": new_source(random, k)}
    page = random.choice(PAGES)
    if page in files and random.random() < 0.5:
        return {name: text for name, text in files.items() if name != page}
    return {**files, page: f"text{random.randrange(9)}"}


def write(package: Path, files: Files):
    for path in package.iterdir():
        if path.name not in files and path.name != "BUCK":
            path.unlink()
    for name, text in files.items():
        _ = (package / name).write_text(text + "\n")


def check(project: Project, files: Files):
    result = project.run(
        *("timeout", "60", "bin/buck2", "build", "//random:redo[0]"),
        "--show-full-simple-output",
    )
    words = expected(files)
    assert (result.returncode == 0) == (words is not None), (files, result.stderr)
    if words is not None:
        assert Path(result.stdout.strip()).read_text().split() == words, files


def test_random_edits(tmp_path: Path):
    random = Random(0)
    files: Files = {
        **{f"{k}.do": SCRIPT.format(k=k) for k in range(SCRIPTS)},
        **{f"{k}.src": new_source(random, k) for k in range(SCRIPTS)},
        **{page: "text" for page in PAGES},
    }
    with copy_project(POC, tmp_path) as project:
        project.write_package("random", BUCK)
        previous = files
        for step in range(STEPS):
            write(project.workspace / "random", files)
            check(project, files)
            if step == STEPS // 2:
                _ = project.buck2("kill")
            undo = random.random() < 0.2
            previous, files = files, previous if undo else edited(random, files)
