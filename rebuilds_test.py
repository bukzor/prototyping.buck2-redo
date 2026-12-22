"""Which rules rerun, and when, as reported by buck2 itself.

Each test has its own copy of the project, with its own buck2 daemon.
"""

import subprocess
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from os import environ
from pathlib import Path
from shutil import copy, copytree, ignore_patterns

import pytest

REPO = Path(__file__).parent

NOW = "root//:now.txt"
HOURLY = "root//:hourly.txt"
RELEASE = "root//upstream:release.txt"
VERSION = "root//upstream:version.txt"
BANNER = "root//upstream:banner.txt"
PROBE = "root//probe:probe"


@dataclass(frozen=True)
class Project:
    root: Path

    @property
    def workspace(self):
        return self.root / "workspace"

    @property
    def release(self):
        return self.root / "out-of-tree/release.txt"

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

    def write_probe(self, cmd: str, srcs: str = "[]"):
        """Define a rule, PROBE, that runs from the project root."""
        package = self.workspace / "probe"
        package.mkdir(exist_ok=True)
        _ = (package / "BUCK").write_text(
            f'genrule(name="probe", out="o", srcs={srcs}, cmd="{cmd}", repo_relative_root=True)'
        )


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    for name in ("workspace", "out-of-tree"):
        _ = copytree(REPO / name, tmp_path / name, ignore=ignore_patterns("buck-out"))
    _ = copy(REPO / "mise.toml", tmp_path)
    project = Project(tmp_path)
    yield project
    _ = project.buck2("kill")


class DescribeHourly:
    def it_reruns_dependents_only_when_the_hour_changes(self, project: Project):
        project.write_probe("cat $(location //:hourly.txt) > $OUT")
        assert project.build(PROBE, now="2030-01-01T05:00") == {NOW, HOURLY, PROBE}
        assert project.build(PROBE, now="2030-01-01T05:59") == {NOW, HOURLY}
        assert project.build(PROBE, now="2030-01-01T06:00") == {NOW, HOURLY, PROBE}

    def it_is_the_time_truncated_to_the_hour(self, project: Project):
        assert project.output(HOURLY, now="2030-01-01T05:59") == "2030-01-01T05\n"


class DescribeNow:
    def it_reruns_every_build(self, project: Project):
        assert project.build(NOW) == {NOW}
        assert project.build(NOW) == {NOW}

    def it_does_not_rerun_while_pinned(self, project: Project):
        assert project.build(NOW, now="pinned") == {NOW}
        assert project.build(NOW, now="pinned") == set()

    def it_keeps_the_daemon(self, project: Project):
        def pid():
            status = project.buck2("status")
            return [line for line in status.splitlines() if '"pid"' in line]

        _ = project.build(NOW, now="1")
        before = pid()
        _ = project.build(NOW, now="2")
        assert before
        assert pid() == before

    def it_fails_without_the_wrapper(self, project: Project):
        buck2 = project.run("mise", "which", "buck2").stdout.strip()
        result = project.run(buck2, "build", HOURLY)
        assert result.returncode != 0
        assert "clock.now is unset: use bin/buck2" in result.stderr


class DescribeOutOfTreeDependency:
    @pytest.mark.parametrize(
        ("edited", "expected"),
        [
            pytest.param("VERSION=1\nDATE=1\n", {NOW, RELEASE}, id="unchanged"),
            pytest.param("VERSION=1\nDATE=2\n", {NOW, RELEASE, VERSION}, id="date"),
            pytest.param(
                "VERSION=2\nDATE=1\n", {NOW, RELEASE, VERSION, BANNER}, id="version"
            ),
        ],
    )
    def it_reruns_only_what_the_edit_reaches(
        self, project: Project, edited: str, expected: set[str]
    ):
        _ = project.release.write_text("VERSION=1\nDATE=1\n")
        assert project.build(BANNER) == {NOW, RELEASE, VERSION, BANNER}
        _ = project.release.write_text(edited)
        assert project.build(BANNER) == expected

    def it_reaches_the_final_output(self, project: Project):
        _ = project.release.write_text("VERSION=1\n")
        assert project.output(BANNER) == "app v1\n"
        _ = project.release.write_text("VERSION=2\n")
        assert project.output(BANNER) == "app v2\n"


class DescribeBuck2WithoutNow:
    """The staleness that now.txt works around.

    A failure here means buck2 has learned to see these edits, and that
    now.txt may no longer be needed.
    """

    def it_misses_edits_to_an_undeclared_file(self, project: Project):
        _ = project.release.write_text("old\n")
        project.write_probe("cat ../out-of-tree/release.txt > $OUT")
        assert project.output(PROBE) == "old\n"
        _ = project.release.write_text("new\n")
        assert project.output(PROBE) == "old\n"

    def it_misses_edits_through_a_symlink(self, project: Project):
        _ = project.release.write_text("old\n")
        project.write_probe("cat $SRCS > $OUT", srcs='["link"]')
        (project.workspace / "probe/link").symlink_to(project.release)
        assert project.output(PROBE) == "old\n"
        _ = project.release.write_text("new\n")
        assert project.output(PROBE) == "old\n"


class DescribeWrapper:
    @pytest.mark.parametrize("command", ["targets", "uquery", "cquery"])
    def it_passes_now_to_queries(self, project: Project, command: str):
        output = project.buck2(
            command, NOW, "--output-attribute", "^cmd$", env={"NOW": "sentinel"}
        )
        assert "sentinel" in output

    def it_passes_shellcheck(self):
        _ = subprocess.run(["shellcheck", REPO / "workspace/bin/buck2"], check=True)
