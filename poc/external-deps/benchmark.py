"""Usage: PYTHONPATH=. python poc/external-deps/benchmark.py

Time builds that depend on a 300 MB outside file, for each way of tracking it.
"""

from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from project import Project, copy_project

POC = Path(__file__).parent
SIZE = 300_000_000
ROUNDS = 7

STAMPS = {
    "stat": """external_stamp("stat", "stat -Lc '%i %s %y %z' {path}")""",
    "hash": """external_stamp("hash", "sha256sum < {path}")""",
    "external_file": """external_file("external_file", "{path}")""",
    "copy": """external_stamp("copy", "cat {path}")""",
}


def build_file(path: Path):
    lines = ['load("//:external.bzl", "external_file", "external_stamp")']
    for name, stamp in STAMPS.items():
        lines.append(stamp.format(path=path))
        lines.append(
            f'genrule(name="use_{name}", out="o", '
            + f'cmd=": $(location :{name}); tail -c 9 {path} > $OUT")'
        )
    return "\n".join(lines)


def milliseconds(project: Project, target: str, path: Path, touch: bool):
    times: list[float] = []
    for _ in range(ROUNDS):
        if touch:
            path.touch()
        start = perf_counter()
        _ = project.buck2("build", target)
        times.append((perf_counter() - start) * 1000)
    return median(times)


def main():
    with TemporaryDirectory() as root, copy_project(POC, Path(root)) as project:
        path = project.outside / "big"
        with path.open("wb") as big:
            _ = big.truncate(SIZE)
        project.write_package("benchmark", build_file(path))
        print(f"{'':14}{'unchanged':>10}{'touched':>10}   (median ms of {ROUNDS})")
        for name in STAMPS:
            target = f"//benchmark:use_{name}"
            _ = project.buck2("build", target)
            unchanged = milliseconds(project, target, path, touch=False)
            touched = milliseconds(project, target, path, touch=True)
            print(f"{name:14}{unchanged:10.0f}{touched:10.0f}")


if __name__ == "__main__":
    main()
