"""A disposable copy of this repo's buck2 project, with its own daemon."""

import subprocess
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from os import environ
from pathlib import Path
from shutil import copy, copytree, ignore_patterns

REPO = Path(__file__).parent


@dataclass(frozen=True)
class Project:
    root: Path

    @property
    def workspace(self):
        return self.root / "workspace"

    @property
    def outside(self):
        return self.root / "out-of-tree"

    def run(self, *cmd: str, env: Mapping[str, str] = {}):
        return subprocess.run(
            cmd,
            cwd=self.workspace,
            env={**environ, **env},
            capture_output=True,
            text=True,
        )

    def buck2(self, *args: str, env: Mapping[str, str] = {}):
        result = self.run("bin/buck2", *args, env=env)
        assert result.returncode == 0, result.stderr
        return result.stdout

    def build(self, *targets: str, now: str | None = None) -> set[str]:
        """Build the targets, and return the labels of the rules that ran."""
        log = self.root / "events.json-lines"
        log.unlink(missing_ok=True)
        env = {} if now is None else {"NOW": now}
        self.buck2("build", *targets, "--event-log", str(log), env=env)
        what_ran = self.buck2("log", "what-ran", str(log))
        return {line.split("\t")[1].split(" ")[0] for line in what_ran.splitlines()}

    def output(self, target: str, now: str | None = None):
        env = {} if now is None else {"NOW": now}
        path = self.buck2("build", target, "--show-full-simple-output", env=env)
        return Path(path.strip()).read_text()

    def write_package(self, name: str, build_file: str):
        package = self.workspace / name
        package.mkdir(exist_ok=True)
        _ = (package / "BUCK").write_text(build_file)


@contextmanager
def copy_project(root: Path) -> Iterator[Project]:
    for name in ("workspace", "out-of-tree"):
        _ = copytree(REPO / name, root / name, ignore=ignore_patterns("buck-out"))
    _ = copy(REPO / "mise.toml", root)
    project = Project(root)
    try:
        yield project
    finally:
        _ = project.run("bin/buck2", "kill")
