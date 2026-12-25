"""After each of many random edits, the outputs are what a clean build would make."""

from os import environ
from pathlib import Path
from random import Random

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

STEPS = 20

pytestmark = pytest.mark.skipif(
    "PATCHED_BUCK2" not in environ, reason="set PATCHED_BUCK2: see the README"
)


def lines(random: Random, words: list[str]):
    return "".join(f"{word}\n" for word in random.sample(words, random.randint(1, 3)))


def edit(random: Random, root: Path) -> str:
    """Change, add or delete one file, and return its path."""
    n = random.randrange(9)
    texts = {
        "app/modules.txt": lines(random, ["util", "gen", "extra"]),
        "tool/modules.txt": lines(random, ["util", "gen", "extra"]),
        "lib/names.txt": lines(random, ["one", "two", "three"]),
        "lib/util.h": f"#define VERSION {n}\n",
        "lib/util.c": f'#include "util.h"\nint util{n}();\n',
        "lib/extra.c": f"int extra{n}();\n",
        "lib/gen.o.do": f"echo special gen {n}\n",
        "lib/util.o.do": f"echo special util {n}\n",
    }
    path = random.choice([*texts, "lib/extra.c"])
    optional = path == "lib/extra.c" or path.endswith(".do")
    if optional and (root / path).exists():
        (root / path).unlink()
    else:
        _ = (root / path).write_text(texts[path])
    return path


def expected_object(lib: Path, module: str) -> str | None:
    """What the scripts should make of this module, or None if it has no source."""
    special = lib / f"{module}.o.do"
    if special.exists():
        return special.read_text().removeprefix("echo ")
    title = f"{module}.o is made of:\n"
    if module == "gen":
        names = (lib / "names.txt").read_text().split()
        source = "".join(f"int {name}() {{ return 0; }}\n" for name in names)
        header = "".join(f"int {name}();\n" for name in names)
        return title + '#include "gen.h"\n' + source + header
    if module == "util":
        return title + (lib / "util.c").read_text() + (lib / "util.h").read_text()
    source = lib / f"{module}.c"
    return title + source.read_text() if source.exists() else None


def expected(root: Path) -> list[str] | None:
    """The text of the two programs, or None if the build should fail."""
    programs: list[str] = []
    for name in ("app", "tool"):
        text = f"{name} links:\n"
        for module in (root / name / "modules.txt").read_text().split():
            linked = expected_object(root / "lib", module)
            if linked is None:
                return None
            text += linked
        programs.append(text)
    return programs


def outputs(project: Project) -> list[str] | None:
    result = project.run(
        *("timeout", "60", "bin/buck2", "build", "//app:app", "//tool:tool"),
        "--show-full-simple-output",
    )
    if result.returncode == 0:
        return [Path(line).read_text() for line in result.stdout.splitlines()]
    message = "lib/extra.o asks for lib/extra.c, which no script makes"
    assert message in result.stderr, result.stderr
    return None


def wrong_steps(project: Project) -> list[str]:
    """The edits after which an output was not what it should be."""
    random = Random(0)
    assert outputs(project) == expected(project.workspace)
    wrong: list[str] = []
    built = 0
    for step in range(STEPS):
        path = edit(random, project.workspace)
        right = expected(project.workspace)
        built += right is not None
        if outputs(project) != right:
            wrong.append(f"step {step}: {path}")
    assert STEPS // 2 < built < STEPS, "both kinds of build should be common"
    return wrong


def test_random_edits(tmp_path: Path):
    with copy_project(POC, tmp_path) as project:
        assert wrong_steps(project) == []


def test_random_edits_can_fail(tmp_path: Path):
    """Without the list of the sources that a script used, some outputs are stale."""
    with copy_project(POC, tmp_path) as project:
        script = project.workspace / "bin/redo-ifchange"
        before = script.read_text()
        record = 'echo "$file" >> "$REDO_USED"'
        assert record in before
        _ = script.write_text(before.replace(record, ":"))
        assert wrong_steps(project) != []
